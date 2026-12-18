from common.testing import approved_teacher
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from apps.courses.models import Course,CourseMember,Classroom,ClassroomSession,Enrollment
from apps.documents.models import KnowledgeDocument,DocumentVersion
from apps.documents.exceptions import DocumentError
from apps.documents.retrieval_scope import resolve_scope, verify_citation_access
from apps.documents.retrieval_adapter import live_scope


class ScopeFixture(TestCase):
    def setUp(self):
        User=get_user_model()
        self.owner=approved_teacher(User.objects.create_user('w3-owner',role='TEACHER'))
        self.student=User.objects.create_user('w3-student',role='STUDENT')
        self.course=Course.objects.create(title='W3',status='PUBLISHED')
        CourseMember.objects.create(course=self.course,user=self.owner,role='OWNER')
        self.member=CourseMember.objects.create(course=self.course,user=self.student,role='STUDENT')
        self.classroom=Classroom.objects.create(course=self.course,name='Class',class_code='W3CLASS')
        self.session=ClassroomSession.objects.create(classroom=self.classroom,title='Session',is_draft=False)
        self.enrollment=Enrollment.objects.create(classroom=self.classroom,student=self.student.student_profile,status='ACTIVE')
        self.doc=KnowledgeDocument.objects.create(course=self.course,session=self.session,uploaded_by=self.owner,title='PDF')
        self.version=DocumentVersion.objects.create(document=self.doc,version_number=1,file_name='a.pdf',
            original_storage_key='a.pdf',file_size_bytes=1,checksum_sha256='a'*64,page_count=1,status='EXTRACTED')
        self.doc.is_published=True;self.doc.published_version=self.version;self.doc.save()


class ScopeTests(ScopeFixture):
    def test_teacher_can_revoke_one_source_and_restore_it_without_reindexing(self):
        client = APIClient()
        url = f'/api/documents/{self.doc.pk}/ai-access/'
        selection = dict(course_id=str(self.course.pk), session_id=str(self.session.pk))
        previous = resolve_scope(self.student, **selection, document_ids=[str(self.doc.pk)])
        client.force_authenticate(self.student)
        self.assertEqual(client.patch(url, {'ai_allowed': False}, format='json').status_code, 404)
        client.force_authenticate(self.owner)
        for bad in ({}, {'ai_allowed': 'false'}, {'ai_allowed': False, 'is_published': False}):
            self.assertEqual(client.patch(url, bad, format='json').status_code, 400)
        for _ in range(2):
            response = client.patch(url, {'ai_allowed': False}, format='json')
            self.assertEqual(response.status_code, 200, response.content)
            self.assertIs(response.json()['ai_allowed'], False)
        for mode in ('qa', 'hint'):
            self.assertEqual(resolve_scope(self.student, **selection, mode=mode).allowed_version_ids, ())
        with self.assertRaises(DocumentError) as changed:
            live_scope(self.student, previous)
        self.assertEqual(changed.exception.code, 'SCOPE_CHANGED')
        with self.assertRaises(DocumentError):
            verify_citation_access(self.student, document_id=self.doc.pk, version_id=self.version.pk)
        client.force_authenticate(self.student)
        row = client.get(f'/api/courses/{self.course.pk}/documents/').json()['results'][0]
        self.assertIs(row['ai_allowed'], False)
        self.assertIs(row['is_published'], True)
        for path, data in (
            ('conversations', {'document_id': str(self.doc.pk)}),
            ('chat', {'mode': 'qa', 'question': 'Nội dung chính?', 'document_ids': [str(self.doc.pk)]}),
            ('chat', {'mode': 'summary', 'question': 'Tóm tắt', 'document_ids': [str(self.doc.pk)]}),
        ):
            response = client.post(f'/api/ai/{path}/', {**selection, **data}, format='json')
            self.assertEqual(response.status_code, 403, response.content)
            self.assertEqual(response.json()['code'], 'DOCUMENT_AI_DISABLED')
        client.force_authenticate(self.owner)
        self.assertEqual(client.patch(url, {'ai_allowed': True}, format='json').status_code, 200)
        self.assertEqual(live_scope(self.student, previous), previous)

    def test_explicit_processing_or_failed_source_is_not_empty_evidence(self):
        for status in ('QUEUED', 'PROCESSING', 'FAILED'):
            with self.subTest(status=status):
                self.version.status = status
                self.version.save(update_fields=['status'])
                with self.assertRaises(DocumentError) as caught:
                    resolve_scope(self.student, self.course.pk, document_ids=[str(self.doc.pk)])
                self.assertEqual((caught.exception.code, caught.exception.status), ('RETRIEVAL_NOT_READY', 503))

    def test_student_published_scope_empty_selection_and_hint(self):
        scope=resolve_scope(self.student,self.course.pk,session_id=self.session.pk,mode='hint')
        self.assertEqual(scope.allowed_version_ids,(str(self.version.pk),))
        self.assertEqual(scope.mode,'hint')
        self.assertEqual(resolve_scope(self.student,self.course.pk,document_ids=[]).allowed_version_ids,())

    def test_draft_unpublished_removed_and_latest_version_are_not_student_sources(self):
        newer=DocumentVersion.objects.create(document=self.doc,version_number=2,file_name='new.pdf',
            original_storage_key='new.pdf',file_size_bytes=1,checksum_sha256='b'*64,page_count=1,status='EXTRACTED')
        self.doc.active_version=newer;self.doc.save()
        self.assertEqual(resolve_scope(self.student,self.course.pk).allowed_version_ids,(str(self.version.pk),))
        self.doc.is_published=False;self.doc.save()
        self.assertEqual(resolve_scope(self.student,self.course.pk).allowed_version_ids,())
        self.assertEqual(resolve_scope(self.owner,self.course.pk,preview=True).allowed_version_ids,(str(newer.pk),))
        with self.assertRaises(DocumentError):resolve_scope(self.student,self.course.pk,preview=True)
        self.session.is_draft=True;self.session.save()
        with self.assertRaises(DocumentError):resolve_scope(self.student,self.course.pk,session_id=self.session.pk)

    def test_revoked_classroom_wrong_ids_and_mode_fail_closed(self):
        self.enrollment.status='WITHDRAWN';self.enrollment.save()
        with self.assertRaises(DocumentError):resolve_scope(self.student,self.course.pk,session_id=self.session.pk)
        self.member.status='REMOVED';self.member.save()
        with self.assertRaises(DocumentError):resolve_scope(self.student,self.course.pk)
        with self.assertRaises(DocumentError):resolve_scope(self.owner,self.course.pk,mode='invalid')

    def test_course_scope_does_not_bypass_session_classroom_membership(self):
        self.enrollment.status='WITHDRAWN';self.enrollment.save()
        self.assertEqual(resolve_scope(self.student,self.course.pk).allowed_version_ids,())

    def test_foreign_document_and_classroom_are_rejected(self):
        foreign=Course.objects.create(title='Foreign',status='PUBLISHED')
        cls=Classroom.objects.create(course=foreign,name='Other',class_code='FOREIGN')
        with self.assertRaises(DocumentError):resolve_scope(self.student,self.course.pk,classroom_id=cls.pk)
        from uuid import uuid4
        with self.assertRaises(DocumentError):resolve_scope(self.student,self.course.pk,document_ids=[str(uuid4())])

    def test_removed_session_or_classroom_is_not_in_course_scope(self):
        self.session.removed_at=timezone.now();self.session.save()
        self.assertEqual(resolve_scope(self.student,self.course.pk).allowed_version_ids,())
        self.session.removed_at=None;self.session.save()
        self.classroom.removed_at=timezone.now();self.classroom.save()
        self.assertEqual(resolve_scope(self.student,self.course.pk).allowed_version_ids,())
