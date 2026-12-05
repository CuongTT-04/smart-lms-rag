from datetime import timedelta
import uuid

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses.assessment_models import Assessment, AssessmentAttempt
from apps.courses.enrollment_services import join_by_code
from apps.courses.models import Classroom, ClassroomSession, CourseMember, Enrollment
from apps.courses.services import create_course, update_course
from apps.notifications.models import Notification
from apps.users.models import User
from common.testing import approved_teacher, authenticate_client


class StudentDashboardTests(TestCase):
    url = '/api/courses/dashboard/'

    def setUp(self):
        self.teacher = approved_teacher(User.objects.create_user('dash-t', role='TEACHER', full_name='Cô Lan'))
        self.student = User.objects.create_user('dash-s', role='STUDENT')
        self.other = User.objects.create_user('dash-other', role='STUDENT')
        self.client = authenticate_client(APIClient(), self.student)
        self.course = create_course(actor=self.teacher, title='Kiến trúc máy tính')
        update_course(actor=self.teacher, course=self.course, changes={'status': 'PUBLISHED'})
        self.room = Classroom.objects.create(course=self.course, name='Lớp A')
        self.other_room = Classroom.objects.create(course=self.course, name='Lớp riêng')
        join_by_code(actor=self.student, class_code=self.room.class_code)
        self.session = ClassroomSession.objects.create(classroom=self.room, title='CPU', is_draft=False)

    def assessment(self, **kwargs):
        return Assessment.objects.create(session=kwargs.pop('session', self.session), title=kwargs.pop('title', 'Bài CPU'),
            kind='TEXT', mode='PRACTICE', is_published=True, due_at=timezone.now() + timedelta(days=2), **kwargs)

    def attempt(self, assessment, **kwargs):
        return AssessmentAttempt.objects.create(assessment=assessment, student=kwargs.pop('student', self.student),
            request_id=uuid.uuid4(), number=1, expires_at=timezone.now() + timedelta(days=1), **kwargs)

    def test_requires_active_student_and_private_response(self):
        self.assertEqual(APIClient().get(self.url).status_code, 401)
        teacher = authenticate_client(APIClient(), self.teacher)
        self.assertEqual(teacher.get(self.url).status_code, 403)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(response.json()['stats']['active_classes'], 1)

    def test_tasks_are_own_published_work_and_submitted_work_is_removed(self):
        todo = self.assessment(title='Cần nộp')
        done = self.assessment(title='Đã nộp')
        self.attempt(done, status='SUBMITTED', submitted_at=timezone.now())
        draft_session = ClassroomSession.objects.create(classroom=self.room, title='Nháp', is_draft=True)
        self.assessment(session=draft_session, title='Bí mật nháp')
        private = ClassroomSession.objects.create(classroom=self.other_room, title='Riêng', is_draft=False)
        self.assessment(session=private, title='Bí mật lớp khác')
        payload = self.client.get(self.url).json()
        self.assertEqual([item['assessment_id'] for item in payload['tasks']], [str(todo.pk)])
        self.assertEqual(payload['stats']['tasks'], 1)
        self.assertEqual(payload['stats']['due_soon'], 1)
        self.assertNotIn('Bí mật', str(payload))
        self.assertNotIn('questions', str(payload))
        self.assertEqual(payload['classrooms'][0]['progress']['percent'], 50)

    def test_only_published_own_results_and_unique_unread_assessments_are_counted(self):
        visible = self.assessment(title='Điểm đã công bố')
        attempt = self.attempt(visible, status='SUBMITTED', submitted_at=timezone.now(), score=8,
            feedback='Làm tốt', grade_published=True)
        hidden = self.assessment(title='Điểm chưa công bố')
        self.attempt(hidden, status='SUBMITTED', submitted_at=timezone.now(), score=9, feedback='KHÔNG LỘ')
        self.attempt(visible, student=self.other, status='SUBMITTED', submitted_at=timezone.now(), score=10, grade_published=True)
        context = {'course_id': str(self.course.pk), 'classroom_id': str(self.room.pk), 'session_id': str(self.session.pk),
            'assessment_id': str(visible.pk), 'attempt_id': str(attempt.pk)}
        Notification.objects.create(event_id='duplicate-grade', recipient=self.student, kind='GRADE_PUBLISHED', title='Có điểm mới', context=context)
        payload = self.client.get(self.url).json()
        self.assertEqual(len(payload['results']), 1)
        self.assertEqual(payload['results'][0]['score'], 8)
        self.assertEqual(payload['results'][0]['feedback'], 'Làm tốt')
        self.assertEqual(payload['stats']['new_results'], 1)
        self.assertNotIn('KHÔNG LỘ', str(payload))
        Notification.objects.filter(recipient=self.student, kind__in=['GRADE_PUBLISHED', 'RESULTS_PUBLISHED']).update(read_at=timezone.now())
        self.assertEqual(self.client.get(self.url).json()['stats']['new_results'], 0)
        visible.results_published = False
        visible.save()
        attempt.grade_published = False
        attempt.save()
        self.assertEqual(self.client.get(self.url).json()['results'], [])

    def test_recent_session_is_persisted_and_rechecked_after_withdrawal_or_removal(self):
        visit = self.url + 'visit/'
        self.assertEqual(self.client.post(visit, {'session_id': str(self.session.pk)}, format='json').status_code, 200)
        payload = self.client.get(self.url).json()
        self.assertEqual(payload['continue_learning']['session_id'], str(self.session.pk))
        self.assertIsNotNone(payload['continue_learning']['last_opened_at'])
        self.session.removed_at = timezone.now()
        self.session.save()
        self.assertIsNone(self.client.get(self.url).json()['continue_learning'])
        Enrollment.objects.filter(classroom=self.room).update(status='WITHDRAWN')
        payload = self.client.get(self.url).json()
        self.assertEqual(payload['classrooms'], [])
        self.assertEqual(payload['tasks'], [])

    def test_visit_rejects_foreign_or_draft_sessions_and_suspended_course_membership(self):
        foreign = ClassroomSession.objects.create(classroom=self.other_room, is_draft=False)
        draft = ClassroomSession.objects.create(classroom=self.room, is_draft=True)
        for session in (foreign, draft):
            self.assertEqual(self.client.post(self.url + 'visit/', {'session_id': str(session.pk)}, format='json').status_code, 404)
        CourseMember.objects.filter(course=self.course, user=self.student).update(status='SUSPENDED')
        self.assertEqual(self.client.get(self.url).json()['classrooms'], [])
        self.assertEqual(self.client.post(self.url + 'visit/', {'session_id': str(self.session.pk)}, format='json').status_code, 404)

    def test_expired_quiz_is_finalized_only_for_current_student(self):
        quiz = Assessment.objects.create(session=self.session, title='Quiz', kind='QUIZ', mode='TEST',
            is_published=True, due_at=timezone.now() + timedelta(days=1),
            questions=[{'id': 'q1', 'prompt': 'CPU?', 'choices': [{'id': 'a', 'text': 'A'}], 'correct_ids': ['a']}])
        own = self.attempt(quiz)
        other = self.attempt(quiz, student=self.other)
        AssessmentAttempt.objects.filter(pk__in=[own.pk, other.pk]).update(expires_at=timezone.now() - timedelta(minutes=1))
        payload = self.client.get(self.url).json()
        own.refresh_from_db(); other.refresh_from_db()
        self.assertEqual(own.status, 'SUBMITTED')
        self.assertEqual(other.status, 'DRAFT')
        self.assertEqual(payload['tasks'], [])
        self.assertEqual(payload['results'], [])

    def test_ayo_options_follow_current_published_document_versions(self):
        from apps.documents.models import KnowledgeDocument, DocumentVersion
        document = KnowledgeDocument.objects.create(course=self.course, session=self.session,
            uploaded_by=self.teacher, title='Slide CPU', is_published=True)
        version = DocumentVersion.objects.create(document=document, version_number=1, file_name='cpu.pdf',
            original_storage_key='test/cpu.pdf', file_size_bytes=1, checksum_sha256='a' * 64, page_count=1)
        document.published_version = version
        document.save()
        options = self.client.get(self.url).json()['study_options']
        self.assertEqual(len(options), 1)
        self.assertEqual(options[0]['target']['document_id'], str(document.pk))
        self.assertTrue(options[0]['target']['assistant'])
        version.removed_at = timezone.now()
        version.save()
        self.assertEqual(self.client.get(self.url).json()['study_options'], [])

    def test_overdue_work_is_distinct_from_upcoming_and_draft_does_not_mean_complete(self):
        overdue = self.assessment(title='Quá hạn')
        Assessment.objects.filter(pk=overdue.pk).update(due_at=timezone.now() - timedelta(days=1))
        upcoming = self.assessment(title='Sắp đến hạn')
        self.attempt(upcoming, text='Bản nháp')
        payload = self.client.get(self.url).json()
        self.assertEqual(payload['stats']['tasks'], 2)
        self.assertEqual(payload['stats']['due_soon'], 1)
        self.assertEqual(payload['tasks'][0]['status'], 'DRAFT')
        self.assertEqual(payload['tasks'][1]['is_overdue'], True)
        self.assertEqual(payload['classrooms'][0]['progress']['percent'], 0)

    def test_whole_assessment_publication_notice_counts_and_can_be_read(self):
        assessment = self.assessment()
        self.attempt(assessment, status='SUBMITTED', submitted_at=timezone.now(), score=7)
        assessment.results_published = True
        assessment.save()
        notice = Notification.objects.get(recipient=self.student, kind='RESULTS_PUBLISHED')
        payload = self.client.get(self.url).json()
        self.assertEqual(payload['stats']['new_results'], 1)
        self.assertIn(str(notice.pk), payload['results'][0]['notification_ids'])
