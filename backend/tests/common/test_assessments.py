from common.testing import approved_teacher
import uuid
import tempfile
from datetime import timedelta
from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile
from django.test import TestCase
from django.test import override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient
from apps.users.models import User
from apps.courses.models import Classroom, ClassroomSession, CourseMember, Enrollment
from apps.courses.services import create_course, update_course
from common.testing import authenticate_client


class AssessmentTests(TestCase):
    def setUp(self):
        storage = tempfile.TemporaryDirectory()
        override = override_settings(ANNOUNCEMENTS_STORAGE_ROOT=storage.name)
        override.enable()
        self.addCleanup(storage.cleanup)
        self.addCleanup(override.disable)
        self.owner = approved_teacher(User.objects.create_user('assessment-owner', role='TEACHER'))
        self.student = User.objects.create_user('assessment-student', role='STUDENT', full_name='=SUM(A1)')
        self.other = User.objects.create_user('assessment-other', role='STUDENT')
        self.course = create_course(actor=self.owner, title='Course')
        update_course(actor=self.owner, course=self.course, changes={'status': 'PUBLISHED'})
        self.room = Classroom.objects.create(course=self.course, name='Room')
        CourseMember.objects.create(course=self.course, user=self.student, role='STUDENT')
        Enrollment.objects.create(classroom=self.room, student=self.student.student_profile)
        self.session = ClassroomSession.objects.create(classroom=self.room, is_draft=False)
        self.base = f'/api/courses/{self.course.pk}/classrooms/{self.room.pk}/sessions/{self.session.pk}/assessments/'
        self.teacher = authenticate_client(APIClient(), self.owner)
        self.learner = authenticate_client(APIClient(), self.student)

    def create(self, **changes):
        payload = {'title': 'Bài tập', 'kind': 'QUIZ', 'mode': 'PRACTICE', 'due_at': (timezone.now() + timedelta(days=1)).isoformat(),
                   'duration_seconds': 600, 'questions': [{'id': 'q1', 'prompt': 'Chọn A', 'choices': [{'id': 'a', 'text': 'A'}, {'id': 'b', 'text': 'B'}], 'correct_id': 'a', 'hint': 'Xem kiến thức A'}]}
        response = self.teacher.post(self.base, {**payload, **changes}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.detail = self.base + response.json()['id'] + '/'
        self.teacher.patch(self.detail, {'is_published': True}, format='json')
        return response.json()

    def start(self, **changes):
        response = self.learner.post(self.detail + 'start/', {'request_id': str(uuid.uuid4()), **changes}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.attempt = self.detail + f'attempts/{response.json()["id"]}/'
        return response.json()

    def save(self, revision=0, **changes):
        return self.learner.patch(self.attempt, {'revision': revision, **changes}, format='json')

    def submit(self, revision=1, **changes):
        return self.learner.post(self.attempt + 'submit/', {'revision': revision, 'confirmed': True, **changes}, format='json')

    def test_unlimited_practice_has_no_attempt_countdown_but_keeps_due_date(self):
        self.create(duration_seconds=None)
        data = self.start()
        self.assertEqual(data['expires_at'], self.learner.get(self.detail).json()['due_at'])
        self.assertEqual(self.save(answers={'q1': 'a'}).status_code, 200)
        self.assertEqual(self.submit().status_code, 200)

    def test_test_quiz_cannot_disable_timer_or_pause(self):
        self.create(mode='TEST')
        response = self.teacher.patch(self.detail, {'duration_seconds': None}, format='json')
        self.assertEqual(response.status_code, 400)
        self.start(fullscreen=True)
        self.assertEqual(self.save(timer_action='pause', answers={'q1': 'a'}).status_code, 400)
        self.assertEqual(self.learner.get(self.attempt).json()['revision'], 0)

    def test_practice_pause_saves_answers_and_resume_preserves_remaining_time(self):
        from unittest.mock import patch
        from apps.courses.assessment_models import AssessmentAttempt
        self.create()
        started = self.start()
        row = AssessmentAttempt.objects.get(pk=started['id'])
        clock = row.timer_updated_at
        with patch('django.utils.timezone.now', return_value=clock + timedelta(seconds=12)):
            paused = self.save(timer_action='pause', answers={'q1': 'a'})
        self.assertEqual(paused.status_code, 200, paused.content)
        self.assertTrue(paused.json()['timer_paused'])
        self.assertAlmostEqual(paused.json()['remaining_seconds'], 588, places=2)
        with patch('django.utils.timezone.now', return_value=clock + timedelta(hours=2)):
            resumed = self.start()
        self.assertEqual(resumed['id'], started['id'])
        self.assertEqual(resumed['answers'], {'q1': 'a'})
        self.assertFalse(resumed['timer_paused'])
        self.assertAlmostEqual(resumed['remaining_seconds'], 588, places=2)

    def test_missing_browser_pause_stops_after_short_lease_and_heartbeat_does_not_restart_it(self):
        from unittest.mock import patch
        from apps.courses.assessment_models import AssessmentAttempt
        self.create()
        started = self.start()
        clock = AssessmentAttempt.objects.get(pk=started['id']).timer_updated_at
        with patch('django.utils.timezone.now', return_value=clock + timedelta(hours=2)):
            response = self.learner.get(self.attempt)
            self.assertEqual(response.json()['status'], 'DRAFT')
            self.assertTrue(response.json()['timer_paused'])
            self.assertAlmostEqual(response.json()['remaining_seconds'], 575, places=2)
            heartbeat = self.save(timer_action='heartbeat')
            self.assertTrue(heartbeat.json()['timer_paused'])
            self.assertAlmostEqual(heartbeat.json()['remaining_seconds'], 575, places=2)

    def test_practice_heartbeat_counts_active_time_and_zero_remaining_finalizes(self):
        from unittest.mock import patch
        from apps.courses.assessment_models import AssessmentAttempt
        self.create(duration_seconds=60)
        started = self.start()
        clock = AssessmentAttempt.objects.get(pk=started['id']).timer_updated_at
        for revision, seconds in enumerate([10, 20, 30, 40, 50]):
            with patch('django.utils.timezone.now', return_value=clock + timedelta(seconds=seconds)):
                response = self.save(revision=revision, timer_action='heartbeat', answers={'q1': 'a'})
                self.assertEqual(response.status_code, 200, response.content)
                self.assertAlmostEqual(response.json()['remaining_seconds'], 60 - seconds, places=2)
        with patch('django.utils.timezone.now', return_value=clock + timedelta(seconds=61)):
            response = self.learner.get(self.attempt)
        self.assertEqual(response.json()['status'], 'SUBMITTED')
        self.assertTrue(response.json()['auto_submitted'])
        self.assertEqual(response.json()['answers'], {'q1': 'a'})

    def test_paused_practice_still_expires_at_due_date(self):
        from unittest.mock import patch
        self.create()
        self.start()
        self.assertEqual(self.save(timer_action='pause').status_code, 200)
        due = timezone.now() + timedelta(days=2)
        with patch('django.utils.timezone.now', return_value=due):
            response = self.learner.get(self.attempt)
        self.assertEqual(response.json()['status'], 'SUBMITTED')
        self.assertTrue(response.json()['auto_submitted'])

    def test_practice_repeat_keys_and_published_results(self):
        self.create()
        self.assertNotIn('correct_id', str(self.learner.get(self.detail).json()))
        self.start()
        self.assertEqual(self.save(answers={'q1': 'a'}).status_code, 200)
        result = self.submit()
        self.assertEqual(result.status_code, 200, result.content)
        self.assertIsNone(result.json()['score'])
        self.assertEqual(self.submit().json()['id'], result.json()['id'])
        self.teacher.patch(self.detail, {'results_published': True, 'solutions_published': True}, format='json')
        self.assertEqual(self.learner.get(self.attempt).json()['score'], 10)
        self.assertNotIn('correct_id', str(self.learner.get(self.detail).json()['questions']))
        self.assertIn('correct_id', str(self.learner.get(self.attempt).json()))
        second = self.start()
        self.assertEqual(second['number'], 2)
        self.assertEqual(self.learner.post(self.detail + 'assistance/', {}, format='json').status_code, 200)

    def test_disabled_practice_keeps_teacher_hints_and_blocks_both_ai_routes(self):
        question_id = str(uuid.uuid4())
        created = self.create(ai_allowed=False, hint='Đọc chương 1', questions=[{
            'id': question_id, 'prompt': 'Chọn A', 'hint': 'Xem kiến thức A', 'correct_id': 'a',
            'choices': [{'id': 'a', 'text': 'A'}, {'id': 'b', 'text': 'B'}],
        }])
        self.assertIs(created['ai_allowed'], False)
        self.assertIs(self.learner.get(self.detail).json()['ai_allowed'], False)
        url = self.detail + 'assistance/'
        hints = self.learner.post(url, {'question_id': question_id}, format='json').json()
        self.assertEqual((hints['hint'], hints['question_hint']), ('Đọc chương 1', 'Xem kiến thức A'))
        self.assertIs(hints['ai_available'], False)
        self.assertIsNone(hints['ai_request'])
        with patch('apps.ai.services.get_runtime') as runtime:
            for payload in ({'question': 'Xin gợi ý'}, {'hint_action': 'initial'}):
                response = self.learner.post(url, {'question_id': question_id, **payload}, format='json')
                self.assertEqual(response.status_code, 403, response.content)
            response = self.learner.post('/api/ai/chat/', {
                'course_id': str(self.course.pk), 'classroom_id': str(self.room.pk),
                'session_id': str(self.session.pk), 'mode': 'hint', 'assessment_id': created['id'],
                'question_id': question_id, 'question': 'Xin gợi ý cho câu này',
            }, format='json')
            self.assertEqual(response.status_code, 403, response.content)
            self.assertEqual(response.json()['code'], 'AI_NOT_ALLOWED')
            runtime.assert_not_called()

    def test_practice_ai_defaults_on_and_teacher_can_change_it_before_attempts(self):
        self.assertIs(self.create(kind='TEXT', questions=[])['ai_allowed'], True)
        for allowed in (False, True, False):
            response = self.teacher.patch(self.detail, {'ai_allowed': allowed}, format='json')
            self.assertEqual(response.status_code, 200, response.content)
            self.assertIs(self.learner.get(self.detail).json()['ai_allowed'], allowed)
        self.start()
        self.assertEqual(self.teacher.patch(self.detail, {'ai_allowed': True}, format='json').status_code, 400)

    def test_test_mode_single_attempt_confirmation_and_warning_only(self):
        self.assertIs(self.create(mode='TEST', kind='TEXT', questions=[], ai_allowed=True)['ai_allowed'], False)
        self.assertEqual(self.learner.post(self.detail + 'start/', {'request_id': str(uuid.uuid4())}, format='json').status_code, 400)
        attempt = self.start(fullscreen=True)
        self.assertEqual(self.save(text='Bài làm').status_code, 200)
        event = {'event_id': str(uuid.uuid4()), 'kind': 'TAB_HIDDEN'}
        self.assertEqual(self.learner.post(self.attempt + 'events/', event, format='json').status_code, 201)
        self.assertEqual(self.learner.post(self.attempt + 'events/', event, format='json').status_code, 201)
        self.assertEqual(self.learner.get(self.attempt).json()['status'], 'DRAFT')
        self.assertEqual(self.submit(confirmed=False).status_code, 400)
        self.assertEqual(self.submit().status_code, 200)
        self.assertEqual(self.learner.post(self.detail + 'start/', {'request_id': str(uuid.uuid4()), 'fullscreen': True}, format='json').status_code, 400)
        self.assertEqual(self.learner.post(self.detail + 'assistance/', {}, format='json').status_code, 403)
        graded = self.teacher.patch(self.attempt + 'grade/', {'score': 7.5, 'feedback': 'Tốt', 'published': True, 'moderation_note': 'Đã xem log, giữ nguyên điểm.'}, format='json')
        self.assertEqual(graded.status_code, 200, graded.content)
        self.assertEqual(self.learner.get(self.attempt).json()['score'], 7.5)
        self.assertEqual(self.learner.get(self.attempt).json()['violation_count'], 1)
        self.teacher.patch(self.attempt + 'grade/', {'score': 8, 'feedback': 'Điều chỉnh', 'published': True}, format='json')
        detail = self.teacher.get(self.attempt).json()
        self.assertEqual(len(detail['grade_history']), 2)
        self.assertEqual(detail['moderation_note'], 'Đã xem log, giữ nguyên điểm.')
        self.assertEqual(attempt['status'], 'DRAFT')

    def test_expired_quiz_autosubmits_saved_answers_and_stale_save_rejected(self):
        from apps.courses.assessment_models import AssessmentAttempt
        self.create(mode='TEST')
        self.start(fullscreen=True)
        self.assertEqual(self.save(answers={'q1': 'a'}).status_code, 200)
        self.assertEqual(self.save(answers={'q1': 'b'}).status_code, 409)
        AssessmentAttempt.objects.filter(pk=self.attempt.rstrip('/').split('/')[-1]).update(expires_at=timezone.now() - timedelta(seconds=1))
        response = self.learner.get(self.attempt)
        self.assertEqual(response.json()['status'], 'SUBMITTED')
        self.assertTrue(response.json()['auto_submitted'])
        self.assertEqual(response.json()['answers'], {'q1': 'a'})

    def test_permissions_immutability_and_export_filter(self):
        self.create()
        self.start()
        outsider = authenticate_client(APIClient(), self.other)
        self.assertEqual(outsider.get(self.attempt).status_code, 404)
        self.assertEqual(self.learner.get(self.detail + 'dashboard/').status_code, 404)
        self.assertEqual(self.learner.get(self.detail + 'export/').status_code, 404)
        self.assertEqual(self.teacher.patch(self.detail, {'mode': 'TEST'}, format='json').status_code, 400)
        self.save(answers={'q1': 'a'})
        self.submit()
        report = self.teacher.get(self.detail + 'dashboard/').json()
        self.assertEqual(report['summary']['submitted'], 1)
        self.assertEqual(report['question_stats'][0]['correct'], 1)
        response = self.teacher.get(self.detail + 'export/?q=does-not-exist')
        self.assertEqual(response.status_code, 200)
        with ZipFile(BytesIO(response.content)) as book:
            self.assertNotIn('=SUM(A1)', book.read('xl/worksheets/sheet1.xml').decode())
        response = self.teacher.get(self.detail + 'export/')
        with ZipFile(BytesIO(response.content)) as book:
            xml = book.read('xl/worksheets/sheet1.xml').decode()
            self.assertIn('=SUM(A1)', xml)
            self.assertNotIn('<f>', xml)
        Enrollment.objects.filter(classroom=self.room).update(status='WITHDRAWN')
        self.assertEqual(self.learner.get(self.attempt).status_code, 404)

    def test_practice_text_resubmit_resets_grade_and_deadline_enforced(self):
        from apps.courses.assessment_models import Assessment
        self.create(kind='TEXT', questions=[])
        self.start()
        self.save(text='Bài lần đầu')
        self.submit()
        self.teacher.patch(self.attempt + 'grade/', {'score': 9, 'published': True}, format='json')
        second = self.start()
        self.assertIsNone(second['score'])
        self.assertEqual(second['text'], 'Bài lần đầu')
        self.save(text='Đã chỉnh sửa')
        Assessment.objects.filter(pk=self.detail.rstrip('/').split('/')[-1]).update(due_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.submit().status_code, 400)
        self.assertEqual(self.learner.get(self.attempt).json()['status'], 'DRAFT')

    def test_validation_rejects_incomplete_quiz_and_invalid_answers(self):
        response = self.teacher.post(self.base, {'title': 'Bad', 'kind': 'QUIZ', 'mode': 'TEST', 'due_at': (timezone.now()+timedelta(days=1)).isoformat(), 'questions': []}, format='json')
        self.assertEqual(response.status_code, 400)
        self.create()
        self.start()
        self.assertEqual(self.save(answers={'q1': 'foreign'}).status_code, 400)

    def test_mixed_single_multiple_questions_grade_exact_sets_and_export_all_choices(self):
        questions = [
            {'id':'q1','prompt':'Một đáp án','multiple':False,'choices':[{'id':'a','text':'A'},{'id':'b','text':'B'}],'correct_ids':['a']},
            {'id':'q2','prompt':'Nhiều đáp án','multiple':True,'choices':[{'id':'a','text':'Alpha'},{'id':'b','text':'Beta'},{'id':'c','text':'Gamma'}],'correct_ids':['a','b']},
            {'id':'q3','prompt':'Chọn nhiều nhưng chỉ một đáp án đúng','multiple':True,'choices':[{'id':'a','text':'A'},{'id':'b','text':'B'}],'correct_ids':['a']},
        ]
        self.create(questions=questions)
        student_questions = self.learner.get(self.detail).json()['questions']
        self.assertEqual([q['multiple'] for q in student_questions], [False, True, True])
        self.assertNotIn('correct_ids', str(student_questions))
        self.start()
        self.assertEqual(self.save(answers={'q1':['a','b']}).status_code,400)
        self.assertEqual(self.save(answers={'q2':['a','a']}).status_code,400)
        self.assertEqual(self.save(answers={'q1':'a','q2':['b','a'],'q3':['a']}).status_code,200)
        self.submit()
        self.teacher.patch(self.detail, {'results_published':True}, format='json')
        self.assertEqual(self.learner.get(self.attempt).json()['score'],10)
        report = self.teacher.get(self.detail+'dashboard/').json()
        self.assertEqual([q['correct'] for q in report['question_stats']],[1,1,1])
        response = self.teacher.get(self.detail+'export/')
        with ZipFile(BytesIO(response.content)) as book:
            xml = book.read('xl/worksheets/sheet2.xml').decode()
            self.assertIn('Alpha; Beta', xml)
        self.start()
        self.save(answers={'q1':'a','q2':['a'],'q3':['a']})
        self.submit()
        self.assertEqual(self.learner.get(self.attempt).json()['score'],6.67)

    def test_single_choice_question_rejects_multiple_answer_keys(self):
        payload = {'title':'Bad single','kind':'QUIZ','mode':'PRACTICE','due_at':(timezone.now()+timedelta(days=1)).isoformat(),
            'questions':[{'id':'q1','prompt':'Chọn','multiple':False,'choices':[{'id':'a','text':'A'},{'id':'b','text':'B'}],'correct_ids':['a','b']}]}
        self.assertEqual(self.teacher.post(self.base,payload,format='json').status_code,400)

    def test_replacing_draft_file_cleans_unreferenced_source_but_keeps_submitted_history(self):
        from apps.courses.assessment_models import AssessmentAttempt
        self.create(kind='TEXT', questions=[])
        self.start()
        def upload(revision, name):
            return self.learner.patch(self.attempt, {'revision': revision, 'file': SimpleUploadedFile(name, b'%PDF-1.7\n%%EOF', content_type='application/pdf')}, format='multipart')
        first = upload(0, 'first.pdf')
        self.assertEqual(first.status_code, 200, first.content)
        attempt = AssessmentAttempt.objects.get(pk=self.attempt.rstrip('/').split('/')[-1])
        storage = attempt.file.storage
        old_key = attempt.file.name
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(upload(1, 'second.pdf').status_code, 200)
        self.assertFalse(storage.exists(old_key))
        attempt.refresh_from_db()
        submitted_key = attempt.file.name
        self.submit(revision=2)
        self.start()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(upload(0, 'third.pdf').status_code, 200)
        self.assertTrue(storage.exists(submitted_key))
        attempt = AssessmentAttempt.objects.get(pk=self.attempt.rstrip('/').split('/')[-1])
        removed_key = attempt.file.name
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.save(revision=1, remove_file=True).status_code, 200)
        self.assertFalse(storage.exists(removed_key))

    def test_file_signature_grade_bounds_and_student_file_privacy(self):
        self.create(kind='TEXT', questions=[])
        self.start()
        bad = self.learner.patch(self.attempt, {'revision': 0, 'file': SimpleUploadedFile('bad.png', b'not-a-png')}, format='multipart')
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.save(text='Text answer').status_code, 200)
        self.submit()
        self.assertEqual(self.teacher.patch(self.attempt+'grade/', {'score': 11}, format='json').status_code, 400)
        outsider = authenticate_client(APIClient(), self.other)
        self.assertEqual(outsider.get(self.attempt+'file/').status_code, 404)

    def test_question_stats_ignores_empty_arrays_blank_strings_and_missing_keys(self):
        from apps.courses.assessment_models import AssessmentAttempt
        questions = [
            {'id': 'q1', 'prompt': 'Chọn nhiều', 'multiple': True, 'choices': [{'id': 'a', 'text': 'A'}, {'id': 'b', 'text': 'B'}], 'correct_ids': ['a']},
            {'id': 'q2', 'prompt': 'Chọn một', 'multiple': False, 'choices': [{'id': 'a', 'text': 'A'}, {'id': 'b', 'text': 'B'}], 'correct_ids': ['a']},
            {'id': 'q3', 'prompt': 'Không trả lời', 'multiple': False, 'choices': [{'id': 'a', 'text': 'A'}, {'id': 'b', 'text': 'B'}], 'correct_ids': ['a']},
            {'id': 'q4', 'prompt': 'Trả lời đúng', 'multiple': False, 'choices': [{'id': 'a', 'text': 'A'}, {'id': 'b', 'text': 'B'}], 'correct_ids': ['a']},
        ]
        created = self.create(questions=questions)
        attempt = self.start()
        # Simulate empty list [], blank string "", missing key, and valid selection.
        AssessmentAttempt.objects.filter(pk=attempt['id']).update(
            status='SUBMITTED',
            submitted_at=timezone.now(),
            answers={'q1': [], 'q2': '', 'q4': 'a'},
        )
        report = self.teacher.get(self.detail + 'dashboard/').json()
        by_id = {row['id']: row for row in report['question_stats']}
        self.assertEqual(by_id['q1']['answered'], 0)
        self.assertEqual(by_id['q2']['answered'], 0)
        self.assertEqual(by_id['q3']['answered'], 0)
        self.assertEqual(by_id['q4']['answered'], 1)
        self.assertEqual(by_id['q4']['correct'], 1)

        # Teacher from another course cannot view dashboard, export, or grade this assessment.
        other_teacher = approved_teacher(User.objects.create_user('assessment-other-teacher', role='TEACHER'))
        other_client = authenticate_client(APIClient(), other_teacher)
        self.assertEqual(other_client.get(self.detail + 'dashboard/').status_code, 404)
        self.assertEqual(other_client.get(self.detail + 'export/').status_code, 404)
        self.assertEqual(other_client.patch(self.attempt + 'grade/', {'score': 5}, format='json').status_code, 404)
        self.assertTrue(created['id'])

    def test_assistance_reports_real_ai_status_question_hint_and_canonical_contract(self):
        from unittest.mock import patch
        from apps.ai.operations import ai_availability

        created = self.create(hint='Ôn lại chương 2')
        with override_settings(AI_GENERATOR='', AI_GENERATION_CONFIG='', AI_INFERENCE_URL=''):
            self.assertEqual(ai_availability(), {'available': False, 'status': 'UNCONFIGURED'})
            unconfigured = self.learner.post(self.detail + 'assistance/', {}, format='json')
        self.assertEqual(unconfigured.status_code, 200)
        self.assertEqual(unconfigured['Cache-Control'], 'private, no-store')
        body = unconfigured.json()
        self.assertFalse(body['ai_available'])
        self.assertEqual(body['ai_status'], 'UNCONFIGURED')
        self.assertEqual(body['ai_endpoint'], '/api/ai/chat/')
        self.assertEqual(body['hint'], 'Ôn lại chương 2')
        self.assertEqual(body['ai_request'], {
            'mode': 'hint',
            'course_id': str(self.course.pk),
            'classroom_id': str(self.room.pk),
            'session_id': str(self.session.pk),
            'assessment_id': created['id'],
        })
        self.assertNotIn('correct_id', str(body))

        with patch('apps.ai.operations.ai_availability', return_value={'available': True, 'status': 'READY'}):
            ready = self.learner.post(self.detail + 'assistance/', {'question_id': 'q1'}, format='json')
        self.assertEqual(ready.status_code, 200)
        ready_body = ready.json()
        self.assertTrue(ready_body['ai_available'])
        self.assertEqual(ready_body['ai_status'], 'READY')
        self.assertEqual(ready_body['question_hint'], 'Xem kiến thức A')
        self.assertEqual(ready_body['ai_request']['question_id'], 'q1')
        self.assertNotIn('correct_id', str(ready_body))

        with patch('apps.ai.operations.ai_availability', return_value={'available': False, 'status': 'UNAVAILABLE'}):
            down = self.learner.post(self.detail + 'assistance/', {}, format='json')
        self.assertEqual(down.status_code, 200)
        self.assertFalse(down.json()['ai_available'])
        self.assertEqual(down.json()['ai_status'], 'UNAVAILABLE')

        self.assertEqual(self.learner.post(self.detail + 'assistance/', {'question_id': 'missing'}, format='json').status_code, 400)
        self.assertEqual(self.learner.post(self.detail + 'assistance/', {'unknown': 1}, format='json').status_code, 400)

        self.create(kind='TEXT', questions=[], hint='Gợi ý tự luận')
        self.assertEqual(self.learner.post(self.detail + 'assistance/', {'question_id': 'q1'}, format='json').status_code, 400)

        with override_settings(AI_GENERATOR='apps.ai.backend_inference.generate_answer', AI_GENERATION_CONFIG='/tmp/cfg.json'):
            with patch('apps.ai.operations.gateway_health', return_value={'status': 'READY', 'replicas': 1, 'in_flight': 0}):
                self.assertEqual(ai_availability(), {'available': True, 'status': 'READY'})
            with patch('apps.ai.operations.gateway_health', return_value={'status': 'UNAVAILABLE', 'code': 'GENERATION_UNAVAILABLE'}):
                self.assertEqual(ai_availability(), {'available': False, 'status': 'UNAVAILABLE', 'code': 'GENERATION_UNAVAILABLE'})

    def test_assistance_blocks_student_during_active_test_attempt(self):
        self.create(title='Ôn tập', mode='PRACTICE')
        practice_detail = self.detail
        self.create(title='Kiểm tra', mode='TEST', kind='TEXT', questions=[])
        self.start(fullscreen=True)
        blocked = self.learner.post(practice_detail + 'assistance/', {}, format='json')
        self.assertEqual(blocked.status_code, 403)
        self.assertEqual(self.save(text='Bài làm kiểm tra').status_code, 200)
        self.assertEqual(self.submit().status_code, 200)
        allowed = self.learner.post(practice_detail + 'assistance/', {}, format='json')
        self.assertEqual(allowed.status_code, 200)

    def test_assistance_delegates_live_ai_hint_and_maps_errors(self):
        from unittest.mock import patch
        from apps.ai.models import ChatResponseRecord
        from apps.documents.exceptions import DocumentError

        created = self.create(hint='Gợi ý chung')
        fake_ai = {
            'request_id': 'placeholder',
            'status': 'ANSWERED',
            'mode': 'hint',
            'answer': 'Hãy đọc mục khái niệm A trong học liệu [1].',
            'citations': [{'label': 1, 'document_id': str(uuid.uuid4()), 'version_id': str(uuid.uuid4()),
                           'chunk_id': 'c1', 'document_title': 'Slide 1', 'page_number': 2,
                           'section_title': 'Mục 1', 'excerpt': 'Khái niệm A'}],
            'timing': {'total_ms': 12.5},
        }
        with patch('apps.ai.services.answer_chat', return_value=dict(fake_ai)) as mocked_chat:
            resp = self.learner.post(
                self.detail + 'assistance/',
                {'question_id': 'q1', 'question': 'Gợi ý cách làm câu 1', 'hint_action': 'initial'},
                format='json',
            )
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertTrue(data['ai_available'])
        self.assertEqual(data['ai_status'], 'READY')
        self.assertEqual(data['question_hint'], 'Xem kiến thức A')
        self.assertEqual(data['ai_response']['answer'], fake_ai['answer'])
        self.assertEqual(data['ai_response']['hint'], {'step': 0, 'action': 'initial', 'can_advance': True})
        self.assertTrue(ChatResponseRecord.objects.filter(pk=data['ai_response']['request_id'], user=self.student).exists())
        call_kwargs = mocked_chat.call_args.kwargs
        self.assertEqual(call_kwargs['data']['mode'], 'hint')
        self.assertEqual(str(call_kwargs['data']['assessment_id']), created['id'])
        self.assertEqual(call_kwargs['data']['question_id'], 'q1')
        self.assertEqual(call_kwargs['tutoring']['action'], 'initial')
        self.assertEqual(call_kwargs['tutoring']['step'], 0)

        missing_q = self.learner.post(self.detail + 'assistance/', {'question': 'Gợi ý giúp em'}, format='json')
        self.assertEqual(missing_q.status_code, 400)
        self.assertEqual(missing_q.json()['code'], 'INVALID_REQUEST')

        with patch('apps.ai.services.answer_chat', side_effect=DocumentError('GENERATION_UNAVAILABLE', 'Down', 503)):
            unavailable = self.learner.post(
                self.detail + 'assistance/',
                {'question_id': 'q1', 'question': 'Gợi ý giúp em'},
                format='json',
            )
        self.assertEqual(unavailable.status_code, 503)
        self.assertEqual(unavailable.json()['code'], 'GENERATION_UNAVAILABLE')
