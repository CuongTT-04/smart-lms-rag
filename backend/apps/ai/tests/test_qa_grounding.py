from unittest import TestCase
from unittest.mock import Mock
from apps.ai.rag.grounding import question_has_support, validate_response_grounding
from apps.ai.rag.base import Reference
from apps.ai.providers import GenerationError
from types import SimpleNamespace


class RelevanceTests(TestCase):
    def test_short_function_question_requires_the_actual_subject(self):
        text = 'DNS chuyển tên miền thành địa chỉ mạng.'
        for question in ('Theo bài giảng, DNS có chức năng gì?', 'Vai trò của DNS là gì?',
                         'DNS dùng để làm gì?'):
            with self.subTest(question=question):
                self.assertTrue(question_has_support(question, [dict(text=text)]))
        for question in ('Theo bài giảng, DHCP có chức năng gì?', 'DNS bảo mật dùng để làm gì?',
                         'Theo tài liệu, máy tính lượng tử là gì?'):
            with self.subTest(question=question):
                self.assertFalse(question_has_support(question, [dict(text=text)]))

    def test_preserve_phrases_even_when_their_syllables_are_stopwords(self):
        source = [dict(text='Hệ thống thông tin quản lý Athena 2019')]
        self.assertTrue(question_has_support(
            'Bài giảng nhắc đến hệ thống thông tin quản lý nào và năm bao nhiêu?', source))
        self.assertTrue(question_has_support(
            'Trích lại nội dung “Hệ thống thông tin quản lý Athena” trong tài liệu.', source))
        self.assertFalse(question_has_support(
            'Bài giảng nhắc đến hệ thống thông tin quản lý nào và năm bao nhiêu?',
            [dict(text='Quản lý dự án'), dict(text='Hệ thống thông tin')]))
        self.assertFalse(question_has_support(
            'Hệ thống thông tin quản lý Athena có bao nhiêu sinh viên?', source))

    def test_explanations_allow_rewording_but_not_scattered_syllables(self):
        q = 'Giải thích sự thay đổi nhiệt độ trung bình theo độ cao địa hình.'
        self.assertTrue(question_has_support(q, [dict(
            text='Nhiệt độ trung bình giảm khi độ cao địa hình tăng.')]))
        self.assertFalse(question_has_support(q, [dict(
            text='Địa điểm. Bình nước. Nhiệt lượng. Cao su. Hình vẽ. Trung tâm.')]))
        self.assertFalse(question_has_support('Hệ thống thông tin là gì?', [dict(text='Bài giảng âm nhạc')]))
        self.assertFalse(question_has_support('Nội dung chính là gì?', []))
        self.assertTrue(question_has_support('Học liệu trình bày nội dung gì?', [dict(text='Âm nhạc')]))

    def test_only_explicit_verbatim_list_can_replace_extra_commentary(self):
        from apps.ai.services import validate_generated_answer
        q = 'Chỉ liệt kê tên các dạng rắn, lỏng và khí.'
        contexts = [dict(source_id='S1', text='Rắn – Lỏng – Khí')]
        output = dict(status='ANSWERED', answer='Rắn, lỏng, khí là ba trạng thái. [1]',
                      references=[dict(label=1, source_id='S1')], usage=None)
        for question, expected in [(q, 'Rắn, Lỏng, Khí [1]'),
                                   ('Phân biệt rắn, lỏng và khí.', output['answer']),
                                   ('Chỉ liệt kê rắn và khí.', output['answer'])]:
            with self.subTest(question=question):
                _, answer, citations = validate_generated_answer(output, contexts, 'qa', question=question)
                self.assertEqual(answer, expected)
                self.assertEqual(citations[0]['excerpt'], contexts[0]['text'])

    def test_list_request_with_extra_instructions(self):
        question = 'Slide nhắc đến các tên HTML, CSS và JavaScript như thế nào? Chỉ liệt kê các tên có trong slide.'
        self.assertTrue(question_has_support(question, [dict(text='HTML – CSS – JavaScript')]))
        self.assertFalse(question_has_support(question, [dict(text='HTML – XML')]))

    def test_semantic_fallback_is_scoped_to_the_verified_hit(self):
        from apps.ai.rag.grounding import semantic_check_for_hit
        source = 'TCP connection lifecycle: open, transfer, close.'
        q = 'Vòng đời kết nối TCP gồm các bước nào?'
        embedding = Mock()
        embedding.embed_chunks.return_value.vectors = (Mock(**{'dot.return_value': .7}), Mock())
        hit = dict(text=source, score=.74)
        check = semantic_check_for_hit(hit, embedding)
        self.assertFalse(question_has_support(q, [hit]))
        self.assertFalse(question_has_support(q, [dict(text='TCP timeout')], semantic_check=check))
        self.assertFalse(question_has_support('UDP có chức năng gì?', [hit], semantic_check=check))
        self.assertFalse(question_has_support('TCP có tốc độ truyền bao nhiêu?', [hit],
            semantic_check=semantic_check_for_hit(dict(hit, score=.2), embedding)))
        embedding.embed_chunks.assert_not_called()
        for _ in range(2):
            self.assertTrue(question_has_support(q, [hit], semantic_check=check))
        embedding.embed_chunks.assert_called_once()
        for row in embedding.embed_chunks.call_args.args[0]:
            self.assertNotIn('TCP', row['text'])
        embedding.embed_chunks.return_value.vectors[0].dot.return_value = .2
        self.assertFalse(question_has_support('Tốc độ truyền TCP tối đa bao nhiêu?', [hit], semantic_check=check))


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
