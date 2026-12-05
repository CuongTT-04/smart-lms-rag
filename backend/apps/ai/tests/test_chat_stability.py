import json
from dataclasses import replace
from unittest import TestCase
from types import SimpleNamespace
from unittest.mock import Mock

from apps.ai.tests import test_rag_pipeline as fixtures
from apps.ai.rag import RAGPipeline
from apps.ai.tests.test_chat_recovery import SequenceProvider
from apps.ai.rag.summary import step, procedure_summary_points
from apps.ai.rag.conversation import validate_copied_claim_sources
from apps.ai.rag.conversation import render_source_selection
from apps.ai.providers.base import GenerationError


class StructuredSequenceProvider(SequenceProvider):
    def generate(self, messages, *, timeout_seconds=None, json_schema=None):
        return super().generate(messages, timeout_seconds=timeout_seconds)


class ChatStabilityTests(TestCase):
    def test_legitimate_course_content_about_pdf_tools_is_not_censored(self):
        text='PdfPipelineOptions thiết lập các tùy chọn xử lý tài liệu PDF.'
        provider=SimpleNamespace(config=SimpleNamespace(max_input_tokens=3584,max_new_tokens=1024,timeout_seconds=90),
            count_tokens=lambda messages: len(messages[-1]['content'])//3,
            generate=Mock(return_value=SimpleNamespace(text=json.dumps({'paragraphs':[dict(text=text,sources=['S1'])]}))))
        self.assertEqual(step(provider,'map',[dict(id='B1',source_id='S1',text=text)])['paragraphs'][0]['text'],text)

    def test_summary_model_input_excludes_pdf_extraction_comments_and_footer(self):
        provider=SimpleNamespace(config=SimpleNamespace(max_input_tokens=3584,max_new_tokens=1024,timeout_seconds=90),
            count_tokens=lambda messages: len(messages[-1]['content'])//3,
            generate=Mock(return_value=SimpleNamespace(text=json.dumps({'paragraphs':[dict(
                text='CPU thực hiện các lệnh.',sources=['S1'])]}))))
        text='CPU thực hiện các lệnh.\n<!-- Image not available. Please use PdfPipelineOptions(generate_picture_images=True) -->\nĐinh Xuân Trường\nComputer Architecture\nJanuary 15, 2023\n9 / 28'
        step(provider,'map',[dict(id='B1',source_id='S1',text=text)])
        request=provider.generate.call_args.args[0][-1]['content']
        self.assertNotIn('PdfPipelineOptions',request)
        self.assertNotIn('Đinh Xuân Trường',request)

    def test_summary_does_not_present_extractor_api_as_course_knowledge(self):
        provider=SimpleNamespace(config=SimpleNamespace(max_input_tokens=3584,max_new_tokens=1024,timeout_seconds=90),
            count_tokens=lambda messages: len(messages[-1]['content'])//3,
            generate=Mock(return_value=SimpleNamespace(text=json.dumps({'paragraphs':[dict(
                text='PdfPipelineOptions là phương thức do tác giả bài giảng phát triển.',sources=['S1'])]}))))
        with self.assertRaises(GenerationError):
            step(provider,'map',[dict(id='B1',source_id='S1',text='CPU thực hiện các lệnh.')])

    def test_automatic_parent_does_not_complete_a_dangling_short_child(self):
        context=replace(self.contexts()[0],text='Khối điều khiển CU\nNhận các tín hiệu đầu vào:\nLệnh từ IR và\n<!-- image -->')
        with self.assertRaises(GenerationError):
            render_source_selection('{"evidence_ids":["E1.3"]}',[context],'Nó nhận tín hiệu nào?')

    def test_short_footer_after_an_image_is_not_a_list_value(self):
        context=replace(self.contexts()[0],text='Khối điều khiển CU\nNhận 3 tín hiệu đầu vào:\nLệnh từ IR\n<!-- image -->\nĐinh Xuân Trường')
        with self.assertRaises(GenerationError):
            render_source_selection('{"evidence_ids":["E1.4"]}',[context],'Tín hiệu nào?')

    def test_selected_short_list_values_keep_their_original_parent_context(self):
        context=replace(self.contexts()[0],text='Khối điều khiển CU\nNhận 3 tín hiệu đầu vào:\nLệnh từ IR\nGiá trị các cờ trạng thái\nXung đồng hồ')
        result=render_source_selection('{"evidence_ids":["E1.3","E1.4","E1.5"]}',[context],
            'Nó điều khiển hoạt động theo tín hiệu nào?')
        self.assertIn('Nhận 3 tín hiệu đầu vào:',result)
        self.assertIn('Xung đồng hồ',result)

    def test_summary_keeps_continuation_points_after_a_map_batch_split(self):
        last=self.contexts()[-1]
        points=procedure_summary_points('map',[dict(id='B4',source_id=last.source_id,text=last.text)])
        self.assertEqual(len(points),2)

    def test_same_literal_definition_on_two_pages_is_displayed_once(self):
        first=replace(self.contexts()[0],text='Khối số học và logic ALU - Arithmetic logic unit')
        second=replace(first,source_id='S2',chunk_id='second',page_number=9)
        result=render_source_selection('{"evidence_ids":["E1.1","E2.1"]}',[first,second],'ALU là gì?')
        self.assertEqual(result.count('Khối số học'),1)
        self.assertNotIn('[2]',result)

    def test_short_control_signals_are_valid_under_selected_source_list_heading(self):
        context=replace(self.contexts()[0],text='Khối điều khiển CU\nNhận các tín hiệu đầu vào:\nLệnh từ IR\nXung đồng hồ')
        result=render_source_selection(json.dumps({'evidence_ids':['E1.1','E1.2','E1.3','E1.4']}),[context],
            'Khối điều khiển CU có chức năng gì?')
        self.assertIn('Lệnh từ IR',result)
        self.assertIn('Xung đồng hồ',result)

    def test_nonprocedure_bare_intro_cannot_disappear_from_multi_part_answer(self):
        first, second=self.contexts()
        third=replace(first,source_id='S3',chunk_id='third',page_number=10,text='Các thành phần của ALU như sau:')
        raw=json.dumps({'evidence_ids':['E1.1','E1.3','E1.4','E2.2','E2.3','E3.1']})
        with self.assertRaises(GenerationError):
            render_source_selection(raw,[first,second,third],'Trình bày chu kỳ CPU và các thành phần của ALU.')

    def test_multi_part_procedure_keeps_selected_non_procedure_fact(self):
        first, second = self.contexts()
        third=replace(first,source_id='S3',chunk_id='third',page_number=10,
            text='Chức năng của ALU là thực hiện phép toán số học và logic.')
        provider=StructuredSequenceProvider([json.dumps({'evidence_ids':['E1.1','E1.3','E1.4','E2.2','E2.3','E3.1']})])
        result=RAGPipeline(provider).generate_answer(question='Trình bày chu kỳ CPU và chức năng của ALU.',
            mode='qa',contexts=[first,second,third],history=[])
        self.assertIn('Chức năng của ALU',result.answer)
        self.assertEqual([r.source_id for r in result.references],['S1','S2','S3'])

    def test_claim_mixing_two_pages_cannot_cite_only_the_definition_page(self):
        first, second = self.contexts()
        first=replace(first,text='ALU là khối số học và logic trong CPU. ALU nhận đầu vào từ thanh ghi.')
        second=replace(second,text='Các phép toán gồm cộng, trừ, nhân, chia, dịch, quay, phủ định và hoặc loại trừ.')
        claim='ALU là khối số học và logic trong CPU, thực hiện cộng, trừ, nhân, chia, dịch, quay, phủ định và hoặc loại trừ.'
        with self.assertRaises(GenerationError) as caught:
            validate_copied_claim_sources(json.dumps({'items':[dict(text=claim,evidence_id='E1.1')]}),[first,second])
        self.assertEqual(caught.exception.validation_reason,'EVIDENCE_QUOTE_MISMATCH')

    def contexts(self):
        fixture = fixtures.RAGPipelineTests(); fixture.setUp()
        return [replace(fixture.first, source_id='S1', page_number=8,
                        text='Chu kỳ CPU (cont.)\nCác bước sau:\nĐọc lệnh.\nGiải mã lệnh.\n<!-- image -->'),
                replace(fixture.first, source_id='S2', chunk_id='second', page_number=9,
                        text='Chu kỳ CPU (cont.)\nTăng PC để trỏ tới lệnh tiếp theo.\nThực hiện lại các bước 1->3 đến hết chương trình.\nVí dụ: Một lệnh.')]

    def test_procedure_uses_selected_source_steps_not_duplicated_model_paraphrases(self):
        contexts = self.contexts()
        provider = StructuredSequenceProvider([json.dumps({'evidence_ids':['E2.3','E1.4','E2.2','E1.3']})])
        result = RAGPipeline(provider).generate_answer(question='Chu kỳ CPU diễn ra theo các bước nào?',
            mode='qa', contexts=contexts, history=[])
        self.assertEqual(result.status, 'ANSWERED')
        self.assertIn('Đọc lệnh.', result.answer)
        self.assertLess(result.answer.index('Đọc lệnh.'), result.answer.index('Giải mã lệnh.'))
        self.assertEqual(result.answer.count('Tăng PC'), 1)
        self.assertIn('Thực hiện lại', result.answer)

    def test_summary_retries_when_continuation_steps_are_missing(self):
        contexts = self.contexts()
        records=[dict(id=f'B{i}',source_id=c.source_id,text=c.text) for i,c in enumerate(contexts,1)]
        provider=SimpleNamespace(config=SimpleNamespace(max_input_tokens=3584,max_new_tokens=1024,timeout_seconds=90),
            count_tokens=lambda messages: len(messages[-1]['content'])//3,
            generate=Mock(side_effect=[SimpleNamespace(text=json.dumps({'paragraphs':[dict(
                text='CPU đọc và giải mã lệnh.',sources=['S1','S2'])]})),
                SimpleNamespace(text=json.dumps({'paragraphs':[dict(text='CPU đọc và giải mã lệnh. '
                    'PC tăng để trỏ tới lệnh tiếp theo; lặp lại các bước đến hết chương trình.',sources=['S1','S2'])]}))]))
        result=step(provider,'map',records)
        self.assertEqual(provider.generate.call_count,2)
        self.assertIn('PC tăng',result['paragraphs'][0]['text'])
        payload=json.loads(provider.generate.call_args.args[0][-1]['content'])
        self.assertTrue(payload['required_points'])

    def test_summary_still_rejects_missing_terminal_steps_after_retry(self):
        records=[dict(id=f'B{i}',source_id=c.source_id,text=c.text) for i,c in enumerate(self.contexts(),1)]
        provider=SimpleNamespace(config=SimpleNamespace(max_input_tokens=3584,max_new_tokens=1024,timeout_seconds=90),
            count_tokens=lambda messages: len(messages[-1]['content'])//3,
            generate=Mock(return_value=SimpleNamespace(text=json.dumps({'paragraphs':[dict(
                text='CPU đọc và giải mã lệnh.',sources=['S1','S2'])]}))))
        from apps.ai.providers.base import GenerationError
        with self.assertRaises(GenerationError) as caught:
            step(provider,'map',records)
        self.assertEqual(caught.exception.validation_reason,'SUMMARY_PROCEDURE_COVERAGE')
