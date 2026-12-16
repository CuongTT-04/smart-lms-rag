"""Regression tests for W10 AI pipeline hardening (Wave 4)."""
import io
import json
import os
from datetime import timedelta
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from uuid import uuid4

from django.utils import timezone

from apps.ai.conversations import send_conversation
from apps.ai.hints import prepare_hint
from apps.ai.models import ChatConversation, ChatTurn, SummaryTask
from apps.ai.providers.base import ModelOutput, TokenUsage
from apps.ai.rag.base import EvidenceContext, ExerciseContext
from apps.ai.rag.tutoring import generate as generate_tutoring_hint
from apps.ai.remote import generate_answer as generate_remote
from apps.ai.summary import advance_summary
from apps.courses.assessment_models import Assessment, AssessmentAttempt
from apps.courses.models import ClassroomSession
from apps.documents.exceptions import DocumentError
from apps.documents.models import DocumentVersion, KnowledgeDocument
from apps.users.teaching_access import TeacherNotApproved
from tests.documents.test_retrieval_scope import ScopeFixture


class Wave4AiHardeningTests(ScopeFixture):
    def test_remote_preserves_400_invalid_request_for_qa_and_tutoring(self):
        config = dict(model='Qwen/Qwen2.5-7B-Instruct', revision='a' * 40,
                      prompt_version='bounded_guidance', max_input_tokens=3584,
                      max_output_tokens=1024, timeout_seconds=30, temperature=0)
        contexts = [dict(source_id='S1', text='CPU là bộ xử lý.', chunk_id='c1',
                         document_id=str(uuid4()), version_id=str(uuid4()),
                         document_title='Bài giảng', page_number=1)]
        env = {'AI_INFERENCE_URL': 'https://example.test', 'AI_INFERENCE_TOKEN': 'x' * 40}
        err = HTTPError(
            'https://example.test/completion', 400, 'Bad Request', {},
            io.BytesIO(json.dumps({'code': 'INVALID_REQUEST'}).encode()),
        )
        with patch.dict(os.environ, env, clear=False), patch('apps.ai.remote_provider.build_opener') as build_opener:
            build_opener.return_value.open.side_effect = err
            with self.assertRaises(DocumentError) as caught:
                generate_remote(
                    question='CPU là gì?', mode='qa', contexts=contexts,
                    exercise=None, config=config, history=[],
                )
        build_opener.return_value.open.assert_called_once()
        self.assertEqual((caught.exception.code, caught.exception.status), ('INVALID_REQUEST', 400))

        err_unsupported = HTTPError(
            'https://example.test/completion', 400, 'Bad Request', {},
            io.BytesIO(json.dumps({'code': 'UNSUPPORTED_FIELDS'}).encode()),
        )
        with patch.dict(os.environ, env, clear=False), patch('apps.ai.remote_provider.build_opener') as build_opener:
            build_opener.return_value.open.side_effect = err_unsupported
            with self.assertRaises(DocumentError) as mismatch:
                generate_remote(
                    question='CPU là gì?', mode='qa', contexts=contexts,
                    exercise=None, config=config, history=[],
                )
        build_opener.return_value.open.assert_called_once()
        self.assertEqual((mismatch.exception.code, mismatch.exception.status), ('GENERATION_CONFIG_MISMATCH', 503))

    def test_send_conversation_preserves_teacher_not_approved_403(self):
        conv = ChatConversation.objects.create(
            user=self.owner,
            course=self.course,
            classroom=self.classroom,
            classroom_session=self.session,
            document=self.doc,
            version=self.version,
        )
        with patch('apps.ai.conversations.answer_chat', side_effect=TeacherNotApproved()):
            with self.assertRaises(TeacherNotApproved):
                send_conversation(user=self.owner, data={
                    'conversation_id': str(conv.pk),
                    'client_message_id': str(uuid4()),
                    'question': 'Chu ky lenh CPU?',
                })
        turn = ChatTurn.objects.get(conversation=conv)
        self.assertEqual((turn.status, turn.error_status, turn.error_code), ('FAILED', 403, 'TEACHER_NOT_APPROVED'))

    def test_advance_summary_keeps_task_pending_on_temporary_exam_block(self):
        task = SummaryTask.objects.create(
            user=self.student,
            client_request_id=str(uuid4()),
            document=self.doc,
            version=self.version,
            selector={
                'course_id': str(self.course.pk),
                'classroom_id': str(self.classroom.pk),
                'session_id': str(self.session.pk),
                'document_ids': [str(self.doc.pk)],
            },
            state={
                'checksum': self.version.checksum_sha256,
                'start': 1,
                'end': 1,
                'pages': 1,
                'synthesis_strategy': 'source_sections_v1',
                'sources': [{
                    'source_id': 'S1',
                    'chunk_id': 'c1',
                    'excerpt': 'CPU',
                    'document_id': str(self.doc.pk),
                    'version_id': str(self.version.pk),
                    'document_title': self.doc.title,
                    'page_number': 1,
                    'section_title': 'P1',
                }],
                'blocks': [{'id': 'B1', 'source_id': 'S1', 'text': 'CPU'}],
                'cursor': 0,
                'notes': [],
                'next_notes': [],
                'steps': 0,
                'config': {'timeout_seconds': 30},
            },
        )
        test_exam = Assessment.objects.create(
            session=self.session, kind='QUIZ', mode='TEST', title='Kiem tra',
            description='Lam bai', duration_seconds=1800,
            due_at=timezone.now() + timedelta(hours=1), is_published=True,
            questions=[{'id': str(uuid4()), 'prompt': 'Q1', 'choices': [{'id': 'a', 'text': 'A'}, {'id': 'b', 'text': 'B'}], 'correct_ids': ['a']}],
        )
        AssessmentAttempt.objects.create(
            assessment=test_exam, student=self.student, request_id=uuid4(),
            number=1, status='DRAFT', expires_at=timezone.now() + timedelta(minutes=30),
        )
        with self.assertRaises(DocumentError) as caught:
            advance_summary(self.student, task.pk)
        self.assertEqual((caught.exception.code, caught.exception.status), ('AI_NOT_ALLOWED', 403))
        task.refresh_from_db()
        self.assertEqual(task.status, 'PENDING')
        self.assertIsNone(task.lease_token)
        self.assertEqual(task.error_code, '')

    def test_prepare_hint_scopes_fingerprint_to_assessment_session(self):
        quiz = Assessment.objects.create(
            session=self.session, kind='TEXT', mode='PRACTICE', title='On tap',
            description='Doc tai lieu.', due_at=timezone.now() + timedelta(days=1), is_published=True,
        )
        _, first_state = prepare_hint(self.student, {
            'course_id': str(self.course.pk),
            'mode': 'hint',
            'assessment_id': str(quiz.pk),
            'hint_action': 'initial',
        })
        other_session = ClassroomSession.objects.create(
            classroom=self.classroom, title='Buoi khac', is_draft=False,
        )
        other_doc = KnowledgeDocument.objects.create(
            course=self.course, session=other_session, uploaded_by=self.owner,
            title='Tai lieu buoi khac', is_published=True,
        )
        other_ver = DocumentVersion.objects.create(
            document=other_doc, version_number=1, file_name='other.pdf',
            original_storage_key='k', file_size_bytes=10, checksum_sha256='0' * 64,
            page_count=1, status='READY', watermark_status='READY',
        )
        other_doc.published_version = other_ver
        other_doc.active_version = other_ver
        other_doc.save(update_fields=['published_version', 'active_version'])

        _, second_state = prepare_hint(self.student, {
            'course_id': str(self.course.pk),
            'mode': 'hint',
            'assessment_id': str(quiz.pk),
            'hint_action': 'initial',
        })
        self.assertEqual(first_state['fingerprint'], second_state['fingerprint'])

    def test_tutoring_splits_long_run_on_practice_draft_into_spans(self):
        long_draft = 'Ban nhap cua toi ' + (' '.join(['fetch decode execute alu register'] * 12))
        self.assertGreater(len(long_draft), 220)
        captured = {}

        def fake_generate(messages, **kwargs):
            captured['regex'] = kwargs['output_regex']
            captured['user'] = json.loads(messages[1]['content'])
            return ModelOutput(
                text='{"draft_state":"PARTIAL","focus":"SEQUENCE","source":"S1","span":"U1"}',
                usage=TokenUsage(input_tokens=100, output_tokens=20),
                finish_reason='eos',
                model_id='Qwen/Qwen2.5-7B-Instruct',
                revision='a' * 40,
                config_hash='b' * 64,
                load_seconds=0.0,
                generation_seconds=0.1,
                elapsed_seconds=0.1,
            )

        provider = MagicMock()
        provider.config.max_new_tokens = 256
        provider.config.max_input_tokens = 2048
        provider.config.context_tokens = 4096
        provider.count_tokens.return_value = 100
        provider.generate.side_effect = fake_generate
        pipeline = MagicMock()
        pipeline.provider = provider
        pipeline.config.max_sources = 3
        pipeline.config.prompt_version = 'bounded_guidance'

        result = generate_tutoring_hint(
            pipeline,
            question=long_draft,
            mode='hint',
            contexts=[EvidenceContext(
                source_id='S1', chunk_id='c1', text='CPU gom Fetch, Decode, Execute.',
                document_id=str(self.doc.pk), version_id=str(self.version.pk),
                document_title=self.doc.title, page_number=1, section_title='Page 1',
            )],
            exercise=ExerciseContext(exercise_id='ex-1', question='Mo ta chu ky lenh CPU.'),
            tutoring={'action': 'practice', 'step': 0, 'history': []},
        )
        self.assertEqual(result.status, 'ANSWERED')
        self.assertIn('U1', captured['user']['student_spans'])
        self.assertIn('"draft_state":"(?:PARTIAL)"', captured['regex'])
