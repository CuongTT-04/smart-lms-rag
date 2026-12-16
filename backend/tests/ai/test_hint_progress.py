from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.utils import timezone
from rest_framework.test import APIClient
from apps.ai.models import ChatResponseRecord
from apps.courses.assessment_models import Assessment
from tests.documents.test_retrieval_scope import ScopeFixture


class HintProgressTests(ScopeFixture):
    def setUp(self):
        super().setUp()
        self.assessment = Assessment.objects.create(
            session=self.session, title='Ôn tập', description='Mô tả chức năng ALU.',
            kind='TEXT', mode='PRACTICE', is_published=True,
            due_at=timezone.now() + timedelta(days=1))
        self.client = APIClient()
        self.client.force_authenticate(self.student)
        self.payload = dict(course_id=str(self.course.pk), session_id=str(self.session.pk),
                            assessment_id=str(self.assessment.pk), mode='hint', question='Gợi ý?')
        self.output = dict(status='ANSWERED', mode='hint', answer='Đọc nguồn [1].',
                           citations=[dict(label=1, page_number=1, document_title='CPU')], timing={})

    def send(self, action, previous=None):
        payload = dict(self.payload, hint_action=action)
        if previous:
            payload['previous_hint_id'] = previous
        with patch('apps.ai.api.views.answer_chat', side_effect=lambda **kw: dict(self.output)):
            return self.client.post('/api/ai/chat/', payload, format='json')

    def test_source_lookup_answers_actual_location_and_saves_the_same_guidance(self):
        self.payload['question'] = 'Em đọc ở đâu trong học liệu để hiểu nội dung này?'
        self.output['citations'] = [dict(label=1, page_number=7, document_title='Bai-hoc-khac.pdf',
                                        section_title='Khái niệm và mối liên hệ')]
        response = self.send('initial')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('Bai-hoc-khac.pdf', data['answer'])
        self.assertIn('trang PDF 7', data['answer'])
        self.assertIn('Khái niệm và mối liên hệ', data['answer'])
        self.assertIn('[1]', data['answer'])
        self.assertNotIn('ch01.pdf', data['answer'])
        saved = ChatResponseRecord.objects.get(pk=data['request_id'])
        self.assertEqual(saved.hint_state['history'][-1]['assistant'], data['answer'])

    def test_navigation_uses_available_labels_and_does_not_invent_missing_locations(self):
        from apps.ai.hints import source_location_hint
        question = 'Có thể tìm ở trang nào trong tài liệu?'
        self.assertIsNone(source_location_hint(question, []))
        self.assertIsNone(source_location_hint(question, [dict(label=1)]))
        citations = [dict(label=2, page_number=11, document_title='Tai-lieu.pdf'),
                     dict(label=3, page_number=11, document_title='Tai-lieu.pdf')]
        answer = source_location_hint(question, citations)
        self.assertIn('[2]', answer)
        self.assertNotIn('[1]', answer)
        self.assertNotIn('[3]', answer)
        self.assertNotIn('mục “', answer)
        self.assertIsNone(source_location_hint('Em cần so sánh hai khái niệm như thế nào?', citations))
        self.assertIsNone(source_location_hint('Hiện tượng này xảy ra ở đâu?', citations))

    def test_steps_keep_model_output_and_pass_server_owned_history(self):
        initial = self.send('initial').json()
        explained = self.send('explain_task', initial['request_id']).json()
        self.assertEqual(explained['hint']['step'], 0)
        first = self.send('next_step', explained['request_id']).json()
        retry = self.send('next_step', explained['request_id']).json()
        self.assertEqual(first['answer'], retry['answer'])
        self.assertEqual(first['hint']['step'], 1)
        last = self.send('next_step', first['request_id']).json()
        self.assertFalse(last['hint']['can_advance'])
        self.assertEqual(last['answer'], self.output['answer'])
        self.assertNotIn('correct_ids', str(last))

    def test_actual_student_question_and_previous_response_reach_generation(self):
        initial = self.send('initial').json()
        self.payload['question'] = 'Bản nháp của tôi: ALU chỉ thực hiện phép cộng. Tôi thiếu nhóm nào?'
        with patch('apps.ai.api.views.answer_chat', return_value=dict(self.output)) as generate:
            result = self.client.post('/api/ai/chat/', dict(self.payload, hint_action='practice',
                previous_hint_id=initial['request_id']), format='json')
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['answer'], self.output['answer'])
        args = generate.call_args.kwargs
        self.assertEqual(args['data']['question'], self.payload['question'])
        self.assertEqual(args['tutoring']['action'], 'practice')
        self.assertEqual(args['tutoring']['history'][-1]['assistant'], self.output['answer'])

    def test_foreign_missing_and_changed_exercise_history_are_rejected(self):
        initial = self.send('initial').json()
        self.assertEqual(self.send('next_step', str(uuid4())).status_code, 404)
        record = ChatResponseRecord.objects.get(pk=initial['request_id'])
        record.user = self.owner
        record.save()
        self.assertEqual(self.send('next_step', initial['request_id']).status_code, 404)
        record.user = self.student
        record.save()
        self.assessment.description = 'Đề đã thay đổi'
        self.assessment.save()
        self.assertEqual(self.send('next_step', initial['request_id']).status_code, 409)

    def test_refusal_has_no_progress_and_next_requires_parent(self):
        self.output.update(status='INSUFFICIENT_EVIDENCE', citations=[])
        result = self.send('initial').json()
        self.assertNotIn('hint', result)
        self.assertIsNone(ChatResponseRecord.objects.get(pk=result['request_id']).hint_state)
        self.assertEqual(self.send('next_step').status_code, 400)
