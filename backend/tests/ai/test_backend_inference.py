import io
import json
import os
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from apps.ai.providers.base import GenerationError
from apps.ai.remote_provider import RemoteModelProvider
from apps.ai.completion_gateway import prompt_digest
from apps.documents.exceptions import DocumentError
from apps.ai.providers.base import ModelConfig, ModelOutput, TokenUsage
from apps.ai.completion_gateway import start_completion_gateway
from types import SimpleNamespace
from urllib.request import Request, urlopen
from urllib.parse import urlsplit


class BackendInferenceTests(TestCase):
    config=dict(model='Qwen/Qwen2.5-7B-Instruct',revision='a09a35458c702b33eeacc393d103063234e8bc28',
                prompt_version='bounded_guidance',max_input_tokens=3584,max_output_tokens=1024,timeout_seconds=90,temperature=0)
    messages=[{'role':'system','content':'Policy from BE'},{'role':'user','content':'Question'}]

    @patch('apps.ai.backend_inference.generate_answer')
    @patch('apps.ai.remote._generate_legacy_answer')
    def test_live_qa_uses_backend_pipeline_and_keeps_profile_history_and_access_check(self, legacy, generate):
        from apps.ai.remote import generate_answer
        before = lambda: None
        arguments = dict(question='Khái niệm này là gì?', mode='qa', contexts=[], exercise=None,
                         config=self.config, history=[], model_profile='base_rag', before_request=before)
        generate.return_value = {'status': 'INSUFFICIENT_EVIDENCE'}
        self.assertEqual(generate_answer(**arguments), generate.return_value)
        self.assertEqual(generate.call_args.kwargs['history'], [])
        self.assertEqual(generate.call_args.kwargs['model_profile'], 'base_rag')
        self.assertIs(generate.call_args.kwargs['before_request'], before)
        legacy.assert_not_called()

    @patch('apps.ai.backend_inference.generate_answer', side_effect=DocumentError('GENERATION_CONFIG_MISMATCH', 'Unavailable', 503))
    @patch('apps.ai.remote._generate_legacy_answer')
    def test_qa_does_not_silently_fall_back_to_old_notebook_policy(self, legacy, generate):
        from apps.ai.remote import generate_answer
        with self.assertRaises(DocumentError):
            generate_answer(question='Q',mode='qa',contexts=[],exercise=None,config=self.config)
        legacy.assert_not_called()

    def test_backend_pipeline_builds_policy_and_rejects_unknown_citation_locally(self):
        from apps.ai.backend_inference import generate_answer
        calls=[]
        def rpc(provider,action,messages,options):
            calls.append((action,messages))
            if action=='count_tokens':return {'count':12}
            return {'output':dict(text='ALU thực hiện phép tính. [99]',usage=dict(input_tokens=12,output_tokens=12),
                    finish_reason='eos',model_id=self.config['model'],revision=self.config['revision'],config_hash='a'*64,
                    load_seconds=0,generation_seconds=0.1,elapsed_seconds=0.1)}
        context=dict(source_id='S1',chunk_id='c1',document_id='11111111-1111-4111-8111-111111111111',
                     version_id='22222222-2222-4222-8222-222222222222',document_title='CPU',page_number=23,
                     text='ALU thực hiện phép tính.')
        with patch.object(RemoteModelProvider,'_rpc',rpc),self.assertRaises(DocumentError) as caught:
            generate_answer(question='ALU làm gì?',mode='qa',contexts=[context],exercise=None,config=self.config)
        self.assertEqual(caught.exception.code,'GENERATION_INVALID_CITATION')
        generated=[messages for action,messages in calls if action=='generate']
        self.assertTrue(generated)
        self.assertIn('Quy tắc xử lý question',generated[0][0]['content'])

    @patch.dict(os.environ,{'AI_INFERENCE_URL':'https://example.test','AI_INFERENCE_TOKEN':'x'*40})
    @patch('apps.ai.remote_provider.build_opener')
    def test_permission_is_checked_again_between_count_and_generate(self,build):
        allowed=[True]
        def guard():
            if not allowed[0]:raise DocumentError('SCOPE_CHANGED','Access revoked',409)
        provider=RemoteModelProvider(self.config,model_profile='base_rag',before_request=guard)
        build.return_value.open.return_value=self.response('count_tokens')
        provider.count_tokens(self.messages)
        allowed[0]=False
        with self.assertRaises(DocumentError) as caught:provider.generate(self.messages)
        self.assertEqual(caught.exception.code,'SCOPE_CHANGED')
        self.assertEqual(build.return_value.open.call_count,1)

    def response(self,action,**changes):
        data=dict(protocol='completion_v1',action=action,receipt=dict(protocol='completion_v1',
                  prompt_sha256=prompt_digest(self.messages),model_profile='base_rag',model_id=self.config['model'],
                  revision=self.config['revision'],device='cuda:1'))
        if action=='count_tokens':data['count']=12
        else:data['output']=dict(text='Nội dung [1]',usage=dict(input_tokens=12,output_tokens=5),finish_reason='eos',
             model_id=self.config['model'],revision=self.config['revision'],config_hash='a'*64,
             load_seconds=0,generation_seconds=0.1,elapsed_seconds=0.1)
        data.update(changes)
        response=io.BytesIO(json.dumps(data).encode())
        response.headers={'X-OHAYO-Model-Profile':'base_rag'}
        return response

    @patch.dict(os.environ,{'AI_INFERENCE_URL':'https://example.test','AI_INFERENCE_TOKEN':'x'*40})
    @patch('apps.ai.remote_provider.build_opener')
    def test_count_cache_and_raw_generation_send_backend_messages_and_constraints(self,build):
        provider=RemoteModelProvider(self.config,model_profile='base_rag')
        build.return_value.open.return_value=self.response('count_tokens')
        self.assertEqual(provider.count_tokens(self.messages),12)
        self.assertEqual(provider.count_tokens(self.messages),12)
        self.assertEqual(build.return_value.open.call_count,1)
        build.return_value.open.return_value=self.response('generate')
        output=provider.generate(self.messages,json_schema={'type':'object'},max_new_tokens=16)
        self.assertEqual(output.text,'Nội dung [1]')
        self.assertEqual(output.config_hash,provider.config.fingerprint())
        payload=json.loads(build.return_value.open.call_args.args[0].data)
        self.assertEqual(payload['messages'],self.messages)
        self.assertEqual(payload['options']['json_schema'],{'type':'object'})
        self.assertEqual(payload['model_profile'],'base_rag')
        self.assertNotIn('question',payload)
        self.assertNotIn('contexts',payload)

    @patch.dict(os.environ,{'AI_INFERENCE_URL':'https://example.test','AI_INFERENCE_TOKEN':'x'*40})
    @patch('apps.ai.remote_provider.build_opener')
    def test_wrong_prompt_revision_or_effective_profile_is_rejected(self,build):
        for field,value in [('prompt_sha256','b'*64),('model_profile','tuned_rag'),('revision','c'*40),('device','cpu')]:
            data=json.loads(self.response('count_tokens').getvalue())
            data['receipt'][field]=value
            response=io.BytesIO(json.dumps(data).encode());response.headers={'X-OHAYO-Model-Profile':'base_rag'}
            build.return_value.open.return_value=response
            with self.subTest(field=field),self.assertRaises(GenerationError):
                RemoteModelProvider(self.config,model_profile='base_rag').count_tokens(self.messages)

    @patch.dict(os.environ,{'AI_INFERENCE_URL':'https://example.test','AI_INFERENCE_TOKEN':'x'*40})
    @patch('apps.ai.remote_provider.build_opener')
    def test_old_gateway_does_not_trigger_a_legacy_fallback(self,build):
        build.return_value.open.side_effect=HTTPError('https://example.test/completion',404,'Not found',{},io.BytesIO(b'{}'))
        with self.assertRaises(GenerationError) as caught:
            RemoteModelProvider(self.config).count_tokens(self.messages)
        self.assertEqual(caught.exception.code,'GENERATION_CONFIG_MISMATCH')
        self.assertEqual(build.return_value.open.call_count,1)

    @patch.dict(os.environ,{'AI_INFERENCE_URL':'http://example.test','AI_INFERENCE_TOKEN':'x'*40})
    @patch('apps.ai.remote_provider.build_opener')
    def test_invalid_transport_fails_without_network(self,build):
        with self.assertRaises(GenerationError):RemoteModelProvider(self.config).count_tokens(self.messages)
        build.assert_not_called()


class CompletionRoundTripTests(TestCase):
    @patch.dict(os.environ,{'AI_INFERENCE_URL':'https://inference.test','AI_INFERENCE_TOKEN':'x'*40})
    def test_backend_qa_memory_general_and_summary_cross_the_raw_http_boundary(self):
        from apps.ai.backend_inference import generate_answer,summarize_step
        config=BackendInferenceTests.config
        model=ModelConfig(context_tokens=6144,max_input_tokens=3584,max_new_tokens=1024,timeout_seconds=90)
        observed=[]
        text='ALU có 2 cổng IN và 1 cổng OUT.'
        def count(messages):return max(1,len(json.dumps(messages,ensure_ascii=False))//8)
        def generate(messages,**options):
            observed.append((messages,options))
            schema=options.get('json_schema',{})
            properties=schema.get('properties',{})
            if 'items' in properties:
                evidence=properties['items']['items']['properties']['evidence_id']['enum'][0]
                raw=json.dumps({'items':[dict(text=text,evidence_id=evidence)]},ensure_ascii=False)
            elif 'paragraphs' in properties:
                raw=json.dumps({'paragraphs':[dict(text=text,sources=['S1'])]},ensure_ascii=False)
            else:raw='Merge sort chia dữ liệu thành các phần nhỏ rồi sắp xếp và trộn lại.'
            return ModelOutput(raw,TokenUsage(count(messages),10),'eos',model.model_id,model.revision,model.fingerprint(),0,0.1,0.1)
        provider=SimpleNamespace(config=model,count_tokens=count,generate=generate)
        def headers(handler):
            class Ack(handler):
                def end_headers(self):
                    self.send_header('X-OHAYO-Model-Profile',self.headers.get('X-OHAYO-Model-Profile','tuned_rag'))
                    return super().end_headers()
            return Ack
        server=start_completion_gateway([SimpleNamespace(provider=provider)],'x'*40,config,port=0,handler_wrapper=headers)
        def open_request(request,timeout):
            routed=Request(f'http://127.0.0.1:{server.server_port}'+urlsplit(request.full_url).path,
                           data=request.data,headers=dict(request.header_items()))
            return urlopen(routed,timeout=timeout)
        context=dict(source_id='S1',chunk_id='c1',document_id='11111111-1111-4111-8111-111111111111',
                     version_id='22222222-2222-4222-8222-222222222222',document_title='CPU',page_number=23,text=text)
        try:
            with patch('apps.ai.remote_provider.build_opener',return_value=SimpleNamespace(open=open_request)):
                qa=generate_answer(question='ALU có những cổng nào?',mode='qa',contexts=[context],exercise=None,config=config,history=[],model_profile='base_rag')
                self.assertEqual(qa['references'],[dict(label=1,source_id='S1')])
                self.assertEqual(qa['_memory']['turns_used'],0)
                memory=generate_answer(question='Nó có những cổng nào?',mode='qa',contexts=[context],exercise=None,config=config,
                    history=[dict(question='ALU có những cổng nào?',answer=qa['answer'])],model_profile='base_rag')
                self.assertEqual(memory['_memory']['turns_used'],1)
                with patch('apps.ai.rag.context_builder.GENERAL_KNOWLEDGE_SYSTEM','BE_CHANGED_POLICY'):
                    general=generate_answer(question='Merge sort là gì?',mode='general',contexts=[],exercise=None,config=config)
                self.assertEqual(general['references'],[])
                summary=summarize_step(phase='map',records=[dict(id='B1',source_id='S1',text=text)],config=config,model_profile='base_rag')
                self.assertEqual(summary['paragraphs'][0]['sources'],['S1'])
            self.assertTrue(all(messages[0]['role']=='system' for messages,_ in observed))
            self.assertTrue(any('BE_CHANGED_POLICY' in messages[0]['content'] for messages,_ in observed))
        finally:
            server.shutdown();server.server_close()
