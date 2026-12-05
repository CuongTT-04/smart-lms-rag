import hashlib
import json
from types import SimpleNamespace
from unittest import TestCase
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from apps.ai.completion_gateway import start_completion_gateway, prompt_digest
from apps.ai.providers.base import ModelConfig, ModelOutput, TokenUsage


class CompletionGatewayTests(TestCase):
    def setUp(self):
        self.calls=[]
        self.config=ModelConfig(context_tokens=6144,max_input_tokens=3584,max_new_tokens=1024,timeout_seconds=90)
        self.public=dict(model=self.config.model_id,revision=self.config.revision,max_input_tokens=3584,
                         max_output_tokens=1024,timeout_seconds=90,temperature=0)
        def generate(messages,**options):
            self.calls.append((messages,options))
            return ModelOutput('Đầu ra thô',TokenUsage(12,5),'eos',self.config.model_id,self.config.revision,
                               self.config.fingerprint(),0,0.1,0.1)
        self.provider=SimpleNamespace(config=self.config,count_tokens=lambda messages:12,generate=generate)
        self.server=start_completion_gateway([SimpleNamespace(provider=self.provider)],'x'*40,self.public,port=0)
        self.url=f'http://127.0.0.1:{self.server.server_port}'
        self.messages=[dict(role='system',content='Prompt được backend quản lý.'),dict(role='user',content='Nội dung câu hỏi')]

    def tearDown(self):
        self.server.shutdown();self.server.server_close()

    def payload(self,**changes):
        return dict(protocol='completion_v1',action='generate',model_profile='tuned_rag',messages=self.messages,
                    prompt_sha256=prompt_digest(self.messages),config=self.public,options={},**changes)

    def call(self,data,token='x'*40,path='/completion'):
        return urlopen(Request(self.url+path,data=json.dumps(data).encode() if data is not None else None,
                       headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'}),timeout=2)

    def test_messages_reach_provider_unchanged_and_output_is_not_interpreted_as_qa(self):
        with self.call(self.payload()) as response:
            result=json.load(response)
        self.assertEqual(self.calls[0][0],self.messages)
        self.assertEqual(result['output']['text'],'Đầu ra thô')
        self.assertEqual(result['receipt']['prompt_sha256'],prompt_digest(self.messages))
        self.assertEqual(result['receipt']['model_profile'],'tuned_rag')
        self.assertNotIn('citations',result['output'])

    def test_count_uses_real_provider_and_does_not_generate(self):
        data=self.payload();data['action']='count_tokens'
        with self.call(data) as response:result=json.load(response)
        self.assertEqual(result['count'],12)
        self.assertEqual(self.calls,[])

    def test_auth_config_hash_and_option_limits_fail_before_generation(self):
        for data,token,status in [
            (self.payload(),'wrong',401),
            ({**self.payload(),'prompt_sha256':'0'*64},'x'*40,400),
            ({**self.payload(),'config':{**self.public,'revision':'b'*40}},'x'*40,409),
            ({**self.payload(),'options':{'max_new_tokens':1025}},'x'*40,400),
            ({**self.payload(),'options':{'timeout_seconds':91}},'x'*40,400),
            ({**self.payload(),'options':{'temperature':1}},'x'*40,400),
            ({**self.payload(),'options':{'output_regex':'x'*20001}},'x'*40,400),
            ({**self.payload(),'options':{'json_schema':{'$ref':'https://private.example'}}},'x'*40,400),
            ({**self.payload(),'model_profile':'base_rag'},'x'*40,400),
        ]:
            with self.subTest(data=data,token=token):
                with self.assertRaises(HTTPError) as caught:self.call(data,token)
                self.assertEqual(caught.exception.code,status)
        self.assertEqual(self.calls,[])

    def test_health_does_not_pin_backend_prompt_version_or_offer_legacy_rag(self):
        with self.call(None,path='/health') as response:health=json.load(response)
        self.assertIn('completion_v1',health['capabilities'])
        self.assertNotIn('prompt_version',health['config'])
        with self.assertRaises(HTTPError) as caught:self.call(self.payload(),path='/generate')
        self.assertEqual(caught.exception.code,404)

    def test_json_constraints_are_forwarded_without_replacing_backend_messages(self):
        options={'json_schema':{'type':'object','properties':{'value':{'type':'string'}},'required':['value'],
                                 'additionalProperties':False},'output_regex':'[a-z]+','max_new_tokens':64,'timeout_seconds':12}
        with self.call({**self.payload(),'options':options}):pass
        self.assertEqual(self.calls[-1],(self.messages,options))
