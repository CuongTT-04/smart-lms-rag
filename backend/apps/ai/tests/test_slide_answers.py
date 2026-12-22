from unittest import TestCase
from uuid import UUID

from apps.ai.rag.base import EvidenceContext
from apps.ai.rag.citations import parse_answer
from apps.ai.rag.conversation import validate_answer_body, validate_inline_citations
from apps.ai.rag.grounding import validate_cited_answer
from apps.ai.rag.slide_answers import slide_answer


def page(n, text, version=2):
    return EvidenceContext(f'S{n}', str(n), text, str(UUID(int=1)), str(UUID(int=version)), 'Slides', n)


class SlideAnswers(TestCase):
    question = 'Nó được mô tả theo các bước nào ?'
    history = [{'question': 'Chu kỳ lệnh là gì ?', 'answer': 'Chu kỳ lệnh CPU.'}]
    first = page(8, 'Chu kỳ xử lý lệnh CPU (cont.)\n1. Nạp mã vào\nRAM\n2. Chuyển tới thanh ghi\nMAR\nTác giả 8 / 28')
    last = page(9, 'Chu kỳ xử lý lệnh CPU (cont.)\n3. Tăng giá trị PC\nVí dụ: chương trình khác')
    glossary = page(6, 'Sơ đồ CPU\n▶ CU: Điều khiển\n▶ ALU: (Arithmetic and Logic Unit) Khối số học và logic')
    ports = page(23, 'Các thành phần CPU\nKhối ALU- Arithmetic logic unit\n▶ ALU có:\n• 2 cổng IN\n• 1 cổng OUT')
    ops = page(24, 'Các thành phần CPU (cont.)\nKhối ALU- Arithmetic logic unit\n▶ Các phép toán:\n• Cộng và trừ\n• Dịch và quay')

    def render(self, question, pages, history=()):
        text = slide_answer(question, pages, history)
        _, answer, refs, _ = parse_answer(text, pages)
        validate_inline_citations(answer)
        validate_answer_body(answer)
        by_id = {p.source_id: p.text for p in pages}
        validate_cited_answer(answer, {r.label: by_id[r.source_id] for r in refs})
        return answer, [r.source_id for r in refs]

    def test_followup_with_wrapped_lines_and_unrelated_list(self):
        pages = [self.last, page(3, 'Nội dung\n1. Mở đầu'), self.first]
        answer, ids = self.render(self.question, pages, self.history)
        self.assertEqual(ids, ['S8', 'S9'])
        self.assertEqual(answer.splitlines(), ['1. Nạp mã vào RAM [1]', '2. Chuyển tới thanh ghi MAR [1]', '3. Tăng giá trị PC [2]'])

    def test_requires_topic_continuity_and_same_version(self):
        pages = [self.first, self.last]
        self.assertIsNone(slide_answer(self.question, pages, []))
        self.assertIsNone(slide_answer(self.question, pages, [dict(question='Chu kỳ nước là gì?', answer='...')]))
        self.assertIsNone(slide_answer(self.question, [self.first, page(9, self.last.text, 3)], self.history))

    def test_each_detail_uses_its_own_page(self):
        answer, ids = self.render('ALU là gì ?', [self.ops, self.glossary, self.ports])
        self.assertEqual(ids, ['S6', 'S23', 'S24'])
        self.assertIn('logic [1]', answer)
        self.assertIn('1 cổng OUT [2]', answer)
        self.assertIn('Dịch và quay [3]', answer)
        self.assertNotIn('CU:', answer)

    def test_no_inferred_details_from_other_versions_or_other_topics(self):
        pages = [self.glossary, page(23, self.ports.text, 3), self.ops]
        self.assertIsNone(slide_answer('CPU là gì?', pages, []))
        self.assertNotIn('cổng', slide_answer('ALU là gì?', pages, []) or '')

    def test_pipeline_keeps_memory_and_maps_only_selected_pages(self):
        from apps.ai.rag import RAGPipeline
        from apps.ai.tests.test_rag_pipeline import FakeProvider
        for question, contexts, history, expected in [
            (self.question, [self.last, self.first], self.history, [8, 9]),
            ('ALU là gì?', [self.ops, self.glossary, self.ports], [], [6, 23, 24]),
        ]:
            with self.subTest(question=question):
                result = RAGPipeline(FakeProvider()).generate_answer(
                    question=question, mode='qa', contexts=contexts, history=history)
                self.assertEqual(result.trace.answer_origin, 'source_selected_extract')
                self.assertEqual(result.trace.memory['turns_used'], len(history))
                self.assertEqual([r.source_id for r in result.references], [f'S{n}' for n in expected])
