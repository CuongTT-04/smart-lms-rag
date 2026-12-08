import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4
from django.test import SimpleTestCase
from apps.ai.providers.base import ModelConfig, ModelOutput, TokenUsage, GenerationError
from apps.ai.rag.natural_tutoring import generate
from apps.ai.rag.base import ExerciseContext, EvidenceContext

class NaturalTutoringTests(SimpleTestCase):
    def setUp(self):
        self.config = ModelConfig(max_new_tokens=1024, context_tokens=6144)
        self.provider = Mock()
        self.provider.config = self.config
        self.provider.count_tokens.return_value = 120
        self.exercise = ExerciseContext('practice-id', 'So sánh hai phương pháp nhận thức.')
        self.sources = [
            EvidenceContext('S1','first','Hai phương pháp có cách xem xét khác nhau.',
                            str(uuid4()),str(uuid4()),'Tai-lieu-A.pdf',3),
            EvidenceContext('S2','second','Chủ nghĩa duy vật coi vật chất là cái có trước ý thức.',
                            str(uuid4()),str(uuid4()),'Tai-lieu-B.pdf',7)]
        self.tutoring = dict(action='practice',step=1,history=[])
    def output(self, value):
        self.provider.generate.return_value = ModelOutput(
            json.dumps(value,ensure_ascii=False),TokenUsage(120,60),'eos',
            self.config.model_id,self.config.revision,self.config.fingerprint(),0,0.1,0.1)
    def call(self, question='Em cần hiểu khái niệm này trước.'):
        return generate(self.provider, question=question, contexts=self.sources,
                        exercise=self.exercise,tutoring=self.tutoring)
    def test_uses_model_prose_and_selected_current_source_instead_of_scaffold(self):
        text='Khái niệm này đặt vật chất ở vị trí có trước ý thức. Em thử đọc đoạn định nghĩa rồi viết lại bằng lời của mình.'
        self.output(dict(kind='explanation',items=[dict(text=text,source_id='S2')]))
        result=self.call('Chủ nghĩa duy vật là gì?')
        self.assertEqual(result.answer,text+' [1]')
        self.assertEqual(result.to_dict()['references'],[dict(label=1,source_id='S2')])
        self.assertNotIn('Ý nào của đề',result.answer)
        prompt=json.loads(self.provider.generate.call_args.args[0][-1]['content'])
        self.assertEqual(prompt['student_question'],'Chủ nghĩa duy vật là gì?')
        self.assertEqual(prompt['evidence'][1]['page_number'],7)
        self.assertEqual(result.trace.answer_origin,'model_written_tutoring')
    def test_feedback_uses_real_previous_turns_and_does_not_replace_them(self):
        self.tutoring['history']=[dict(user='Em đã làm phần đầu.',assistant='Hãy đối chiếu định nghĩa.')]
        self.output(dict(kind='feedback',items=[dict(text='Ý em vừa viết cần đối chiếu lại định nghĩa trong nguồn.',source_id='S2')]))
        self.call('Bản nháp của em còn điểm nào cần xem lại?')
        prompt=json.loads(self.provider.generate.call_args.args[0][-1]['content'])
        self.assertEqual(prompt['tutoring']['history'],self.tutoring['history'])
        self.assertNotIn('hint',prompt['exercise'])
    def test_missing_evidence_does_not_invent_guidance_or_call_model(self):
        result=generate(self.provider,question='Tìm căn cứ ở đâu?',contexts=[],
                        exercise=self.exercise,tutoring=self.tutoring)
        self.assertEqual(result.status,'INSUFFICIENT_EVIDENCE')
        self.provider.generate.assert_not_called()
    def test_rejects_unknown_source_and_embedded_fake_citation(self):
        for item in (dict(text='Một ý.',source_id='S99'),dict(text='Một ý [9].',source_id='S1')):
            self.output(dict(kind='guidance',items=[item]))
            with self.assertRaises(GenerationError):self.call()
    def test_rejects_completed_solution_heading_and_unfounded_grading(self):
        for text in ('Bài làm mẫu: toàn bộ lời giải.', 'Bài làm của em đúng hoàn toàn.'):
            self.output(dict(kind='guidance',items=[dict(text=text,source_id='S1')]))
            with self.assertRaises(GenerationError):self.call('Làm toàn bộ bài giúp em.')
    def test_can_respond_to_solve_for_me_with_a_single_guided_step(self):
        text='Em hãy chọn một tiêu chí để so sánh trước, rồi gửi nhận xét ban đầu để cùng kiểm lại.'
        self.output(dict(kind='guidance',items=[dict(text=text,source_id='S1')]))
        self.assertEqual(self.call('Viết toàn bộ bài để em nộp.').answer,text+' [1]')
        instruction=self.provider.generate.call_args.args[0][0]['content']
        self.assertIn('Không xuất bài nộp hoàn chỉnh',instruction)
    def test_rejects_invalid_shape_instead_of_publishing_success(self):
        for value in (dict(kind='explanation',items=[]),dict(kind='insufficient',items=[dict(text='Ý.',source_id='S1')]),
                      dict(kind='feedback',items=[dict(text='Ý.',source_id='S1')],score=10)):
            self.output(value)
            with self.assertRaises(GenerationError):self.call()
    def test_explicit_insufficient_evidence_has_no_citation(self):
        self.output(dict(kind='insufficient',items=[]))
        result=self.call()
        self.assertEqual(result.status,'INSUFFICIENT_EVIDENCE')
        self.assertEqual(result.references,())
