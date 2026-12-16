import json
from dataclasses import replace
from unittest import TestCase
from apps.ai.rag import RAGPipeline
from apps.ai.rag.conversation import definition_evidence, validate_definition_coverage
from apps.ai.providers import GenerationError
from apps.ai.tests.test_chat_recovery import SequenceProvider
from apps.ai.tests.test_rag_pipeline import RAGPipelineTests


class StructuredProvider(SequenceProvider):
    def generate(self, messages, *, timeout_seconds=None, json_schema=None):
        self.schema = json_schema
        return super().generate(messages, timeout_seconds=timeout_seconds)


class NaturalQATests(TestCase):
    def setUp(self):
        fixture = RAGPipelineTests()
        fixture.setUp()
        self.definition = replace(fixture.first, text='Quang hợp là quá trình chuyển năng lượng ánh sáng thành năng lượng hóa học.')
        self.background = replace(self.definition, source_id='S2', chunk_id='background',
                                  text='Quang hợp có nhiều hình thức khác nhau trong tự nhiên.')

    def raw(self, text, evidence_id):
        return json.dumps({'items':[{'text':text,'evidence_id':evidence_id}]}, ensure_ascii=False)

    def test_definition_first_uses_model_explanation_not_a_literal_quote(self):
        paraphrase = 'Quang hợp chuyển năng lượng từ ánh sáng sang dạng hóa học.'
        provider = StructuredProvider([self.raw(paraphrase,'E1.1')])
        result = RAGPipeline(provider).generate_answer(question='Quang hợp là gì?',mode='qa',
                        contexts=[self.definition,self.background],history=[])
        self.assertEqual(result.answer, paraphrase+' [1]')
        self.assertNotIn('Trích học liệu',result.answer)
        self.assertEqual(provider.generate_calls,1)
        self.assertIn('trợ lý HỎI ĐÁP',provider.requests[0][0]['content'])
        self.assertEqual(provider.schema['required'],['items'])
        self.assertEqual(len(result.trace.used_source_ids),1)
        self.assertNotIn(self.background.text,provider.requests[0][-1]['content'])

    def test_background_only_answer_is_repaired_into_a_definition_without_switching_to_quotes(self):
        context = replace(self.definition,text=self.definition.text+'\n'+self.background.text)
        provider = StructuredProvider([
            self.raw('Quang hợp có nhiều hình thức trong tự nhiên.','E1.2'),
            self.raw('Quang hợp chuyển năng lượng ánh sáng thành năng lượng hóa học.','E1.1')])
        result = RAGPipeline(provider).generate_answer(question='Nêu khái niệm quang hợp',mode='qa',
                        contexts=[context],history=[])
        self.assertEqual(provider.generate_calls,2)
        self.assertEqual(result.trace.answer_origin,'model_text_retried')
        self.assertNotIn('Trích học liệu',result.answer)
        payload = json.loads(provider.requests[1][-1]['content'])
        self.assertEqual(payload['repair_feedback']['required_evidence_ids'],['E1.1'])

    def test_definition_detection_is_not_tied_to_a_subject_or_a_course(self):
        for topic in ['Triết học','Chủ nghĩa duy vật','Áp suất','Biến số']:
            context = replace(self.definition,text=topic+' là một khái niệm được trình bày trong học liệu.')
            self.assertEqual(definition_evidence(topic+' là gì?',[context])['evidence_ids'],['E1.1'])

    def test_unknown_or_compound_question_does_not_invent_a_definition(self):
        for question in ['Khái niệm khác là gì?','So sánh quang hợp và hô hấp','Quang hợp là gì và diễn ra ở đâu?']:
            self.assertIsNone(definition_evidence(question,[self.definition]))
        validate_definition_coverage('Quang hợp là gì?', '{"items":[]}', [self.definition])

    def test_unavailable_citation_is_still_rejected(self):
        provider = StructuredProvider([self.raw('Quang hợp chuyển năng lượng.','E99.1')])
        with self.assertRaises(GenerationError):
            RAGPipeline(provider).generate_answer(question='Quang hợp là gì?',mode='qa',
                            contexts=[self.definition],history=[])

    def test_indirect_definition_is_supported_without_subject_specific_rules(self):
        context = replace(self.definition,text='Những người cho rằng vật chất có trước ý thức được coi là các nhà duy vật; học thuyết của họ hợp thành các môn phái của chủ nghĩa duy vật.')
        self.assertEqual(definition_evidence('Chủ nghĩa duy vật là gì?',[context])['evidence_ids'],['E1.1'])

    def test_context_selector_prioritizes_definition_without_adding_or_rewriting_candidates(self):
        from dataclasses import asdict
        from apps.ai.retrieval.reranker import DefinitionContextSelector
        def hit(context):
            source = asdict(context)
            for key in ['source_id','chunk_id','text']:
                source.pop(key)
            return {'chunk_id':context.chunk_id,'text':context.text,'source':source,'score':0.5}
        candidates = [hit(self.background),hit(self.definition)]
        ranked = DefinitionContextSelector().rank('Quang hợp là gì?',candidates,[])
        self.assertIs(ranked[0],candidates[1])
        self.assertEqual({row['chunk_id'] for row in ranked},{row['chunk_id'] for row in candidates})
        self.assertEqual(DefinitionContextSelector().rank('Liệt kê các hình thức quang hợp',candidates,[]),candidates)
