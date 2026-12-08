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
