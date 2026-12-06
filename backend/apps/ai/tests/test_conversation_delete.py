from datetime import timedelta
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.ai.models import ChatConversation, ChatTurn
from apps.courses.models import Course, CourseMember
from apps.documents.models import DocumentVersion, KnowledgeDocument
from common.testing import approved_teacher


class ConversationDeleteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.teacher = approved_teacher(User.objects.create_user('del_teacher', role='TEACHER', password='test'))
        cls.student = User.objects.create_user('del_student', role='STUDENT', password='test')
        cls.other_student = User.objects.create_user('del_other', role='STUDENT', password='test')
        cls.course = Course.objects.create(title='Hệ điều hành', status='PUBLISHED')
        CourseMember.objects.create(course=cls.course, user=cls.teacher, role='OWNER', status='ACTIVE')
        CourseMember.objects.create(course=cls.course, user=cls.student, role='STUDENT', status='ACTIVE')
        CourseMember.objects.create(course=cls.course, user=cls.other_student, role='STUDENT', status='ACTIVE')
        cls.document = KnowledgeDocument.objects.create(
            course=cls.course, uploaded_by=cls.teacher, title='Slide 1', is_published=True,
        )
        cls.version = DocumentVersion.objects.create(
            document=cls.document, version_number=1, file_name='s1.pdf',
            original_storage_key='originals/s1.pdf', file_size_bytes=100,
            checksum_sha256='a' * 64, page_count=1, status='READY',
            indexed_at=timezone.now(),
        )
        cls.document.published_version = cls.version
        cls.document.active_version = cls.version
        cls.document.save(update_fields=['published_version', 'active_version'])

    def auth_client(self, user):
        client = APIClient()
        token = str(RefreshToken.for_user(user).access_token)
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        return client

    def create_conv(self, owner, status='COMPLETED'):
        conv = ChatConversation.objects.create(
            user=owner, course=self.course, document=self.document, version=self.version, title='ALU là gì?',
        )
        ChatTurn.objects.create(
            conversation=conv,
            client_message_id=uuid4(),
            position=1,
            question='ALU là gì?',
            status=status,
            lease_expires_at=timezone.now() + timedelta(minutes=3) if status == 'PENDING' else None,
        )
        return conv

    def test_owner_can_delete_conversation_and_turns_cascade(self):
        conv = self.create_conv(self.student)
        client = self.auth_client(self.student)
        resp = client.delete(f'/api/ai/conversations/{conv.pk}/')
        self.assertEqual(resp.status_code, 204)
        self.assertFalse(ChatConversation.objects.filter(pk=conv.pk).exists())
        self.assertEqual(ChatTurn.objects.filter(conversation_id=conv.pk).count(), 0)
        self.assertEqual(client.get(f'/api/ai/conversations/{conv.pk}/').status_code, 404)

    def test_other_user_or_teacher_cannot_delete_another_users_conversation(self):
        conv = self.create_conv(self.student)
        for actor in (self.other_student, self.teacher):
            resp = self.auth_client(actor).delete(f'/api/ai/conversations/{conv.pk}/')
            self.assertEqual(resp.status_code, 404)
        self.assertTrue(ChatConversation.objects.filter(pk=conv.pk).exists())

    def test_pending_conversation_cannot_be_deleted_while_processing(self):
        conv = self.create_conv(self.student, status='PENDING')
        resp = self.auth_client(self.student).delete(f'/api/ai/conversations/{conv.pk}/')
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data['code'], 'CONVERSATION_BUSY')
        self.assertTrue(ChatConversation.objects.filter(pk=conv.pk).exists())
