from dataclasses import replace
from unittest import TestCase
from apps.ai.rag.grounding import question_has_support, validate_response_grounding
from apps.ai.rag.base import Reference
from apps.ai.providers import GenerationError
from types import SimpleNamespace


class QAGroundingTests(TestCase):
    def setUp(self):
        self.contexts = [dict(source_id='S1',text='Triết học nghiên cứu những quy luật chung nhất của thế giới và vị trí của con người.')]

    def result(self, answer):
        return SimpleNamespace(status='ANSWERED',answer=answer,references=[Reference(label=1,source_id='S1')])

    def test_unrelated_entities_and_subjects_are_not_backed_by_philosophy(self):
        for question in ['Messi là ai?','Naomi Osaka là ai?','Quang hợp là gì?','Cách nấu món sushi?']:
            with self.subTest(question=question):
                self.assertFalse(question_has_support(question,self.contexts))

    def test_same_name_is_allowed_when_it_really_occurs_in_the_source(self):
        self.assertTrue(question_has_support('Messi là ai?',[dict(text='Lionel Messi là cầu thủ bóng đá người Argentina.')]))

    def test_on_topic_and_generic_followups_are_not_forced_into_literal_quotes(self):
        for question in ['Triết học là gì?','Vai trò của con người trong thế giới?','Giải thích rõ hơn']:
            self.assertTrue(question_has_support(question,self.contexts))
        validate_response_grounding(self.result('Triết học tìm hiểu quy luật của thế giới và vị trí con người. [1]'),self.contexts)

    def test_unrelated_answer_cannot_be_certified_by_a_valid_citation_id(self):
        for answer in ['Messi là cầu thủ bóng đá nổi tiếng người Argentina. [1]',
                       'Quang hợp chuyển năng lượng ánh sáng thành năng lượng hóa học. [1]',
                       'Naomi Osaka là vận động viên quần vợt. [1]']:
            with self.subTest(answer=answer),self.assertRaises(GenerationError):
                validate_response_grounding(self.result(answer),self.contexts)

    def test_no_source_claims_are_not_checked_for_a_refusal(self):
        result=self.result('Chưa đủ căn cứ.')
        result.status='INSUFFICIENT_EVIDENCE'
        validate_response_grounding(result,[])


class GroundingRegressionTests(QAGroundingTests):
    def test_scattered_syllables_cannot_support_a_requested_subject(self):
        noise = [dict(source_id='S1', text='Triết học tổng hợp tri thức. Cá nhân nhận thức thế giới khách quan.')]
        for question in ['quá trình quang hợp là gì?', 'giải thích về bom hạt nhân',
                         'Giải thích về máy tính lượng tử']:
            with self.subTest(question=question):
                self.assertFalse(question_has_support(question, noise))

    def test_a_subject_in_real_material_is_allowed_across_domains(self):
        pairs = [
            ('quá trình quang hợp là gì?', 'Quang hợp chuyển năng lượng ánh sáng thành năng lượng hóa học.'),
            ('giải thích về bom hạt nhân', 'Bom hạt nhân sử dụng năng lượng từ phản ứng hạt nhân.'),
            ('Chủ nghĩa duy vật là gì?', 'Chủ nghĩa duy vật thừa nhận vật chất có trước ý thức.'),
            ('API là gì?', 'API cung cấp giao diện lập trình ứng dụng.'),
        ]
        for question, text in pairs:
            with self.subTest(question=question):
                self.assertTrue(question_has_support(question, [dict(text=text)]))

    def test_unrelated_following_sentence_cannot_hide_behind_supported_opening(self):
        answer = ('Triết học nghiên cứu quy luật chung nhất của thế giới và vị trí con người. '
                  'Quang hợp sử dụng ánh sáng để tạo glucose và oxy. [1]')
        with self.assertRaises(GenerationError):
            validate_response_grounding(self.result(answer), self.contexts)

    def test_short_unrelated_claim_is_checked_too(self):
        with self.assertRaises(GenerationError):
            validate_response_grounding(self.result('Messi. [1]'), self.contexts)

    def test_local_sentence_citation_does_not_borrow_from_other_references(self):
        from apps.ai.rag.grounding import validate_cited_answer
        with self.assertRaises(GenerationError):
            validate_cited_answer('Quang hợp tạo glucose. [1]', {1: self.contexts[0]['text'],
                2: 'Quang hợp tạo glucose từ carbon dioxide.'})

    def test_service_checks_qa_output_even_for_a_custom_generator(self):
        from apps.ai.services import validate_generated_answer
        from apps.documents.exceptions import DocumentError
        output = dict(status='ANSWERED', answer='Quang hợp tạo glucose và oxy. [1]',
                      references=[dict(label=1, source_id='S1')], usage=None)
        with self.assertRaises(DocumentError) as caught:
            validate_generated_answer(output, self.contexts, 'qa')
        self.assertEqual(caught.exception.code, 'GENERATION_EVIDENCE_MISMATCH')

    def test_general_and_hint_keep_their_own_validation(self):
        from apps.ai.services import validate_generated_answer, validate_general_answer
        output = dict(status='ANSWERED', answer='Quang hợp tạo glucose và oxy.', references=[], usage=None)
        self.assertEqual(validate_general_answer(output)[0], 'ANSWERED')
        output.update(answer='Hãy xem lại các khái niệm trong đề. [1]',
                      references=[dict(label=1, source_id='S1')])
        self.assertEqual(validate_generated_answer(output, self.contexts, 'hint')[0], 'ANSWERED')
