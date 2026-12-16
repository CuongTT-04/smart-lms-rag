"""Remote tokenization/completion provider; BE owns every prompt and validator."""
import json
import math
import os
from time import monotonic
from urllib.request import Request, build_opener
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

from .completion_gateway import PROTOCOL, compute_config, prompt_digest
from .providers.base import GenerationError, ModelConfig, ModelOutput, TokenUsage
from .providers.local import LocalModelProvider
from .remote import NoRedirect


class RemoteModelProvider:
    def __init__(self, config, *, model_profile='tuned_rag', before_request=None):
        if model_profile not in ('base_rag','tuned_rag'):
            raise GenerationError('INVALID_REQUEST','Unknown model profile')
        self.public=compute_config(config)
        self.config=ModelConfig(model_id=config['model'],revision=config['revision'],device='cuda:0',
            context_tokens=config.get('context_tokens',6144),max_input_tokens=config['max_input_tokens'],
            max_new_tokens=config['max_output_tokens'],timeout_seconds=config['timeout_seconds'])
        self.model_profile=model_profile
        self.before_request=before_request
        self.deadline=monotonic()+self.config.timeout_seconds
        self._counts={}

    def _rpc(self,action,messages,options):
        messages=LocalModelProvider._messages(messages)
        digest=prompt_digest(messages)
        if self.before_request is not None:self.before_request()
        try:
            url=os.environ['AI_INFERENCE_URL'].rstrip('/')
            parsed=urlsplit(url);token=os.environ['AI_INFERENCE_TOKEN']
            if (parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password
                    or parsed.path or parsed.query or parsed.fragment or len(token)<32):
                raise GenerationError('GENERATION_CONFIG_MISMATCH','Invalid inference configuration')
            left=self.deadline-monotonic()
            if left<=0:raise GenerationError('GENERATION_TIMEOUT','Generation deadline expired')
            payload=dict(protocol=PROTOCOL,action=action,model_profile=self.model_profile,messages=messages,
                         prompt_sha256=digest,config=self.public,options=options)
            body=json.dumps(payload,ensure_ascii=False,allow_nan=False).encode()
            if len(body)>1024*1024:raise GenerationError('INVALID_REQUEST','Oversized completion request')
            request=Request(url+'/completion',data=body,headers={'Authorization':'Bearer '+token,
                'Content-Type':'application/json','ngrok-skip-browser-warning':'1','X-OHAYO-Model-Profile':self.model_profile})
            with build_opener(NoRedirect()).open(request,timeout=min(left+2,100,12 if action=='count_tokens' else 100)) as response:
                raw=response.read(1024*1024+1)
                profile=response.headers.get('X-OHAYO-Model-Profile')
            if len(raw)>1024*1024:raise ValueError('Oversized completion response')
            data=json.loads(raw)
            expected={'protocol','action','receipt','count' if action=='count_tokens' else 'output'}
            receipt=data.get('receipt')
            if (set(data)!=expected or data['protocol']!=PROTOCOL or data['action']!=action or not isinstance(receipt,dict)
                    or set(receipt)!={'protocol','prompt_sha256','model_profile','model_id','revision','device'}
                    or receipt['protocol']!=PROTOCOL or receipt['prompt_sha256']!=digest
                    or receipt['model_profile']!=self.model_profile or profile!=self.model_profile
                    or receipt['model_id']!=self.config.model_id or receipt['revision']!=self.config.revision
                    or receipt['device'] not in ('cuda:0','cuda:1')):
                raise ValueError('Completion receipt mismatch')
            return data
        except GenerationError:raise
        except HTTPError as error:
            try:code=json.loads(error.read(4096)).get('code')
            except Exception:code=None
            if error.code in (401,404,409) or code in ('INVALID_MODEL_PROFILE', 'UNSUPPORTED_FIELDS'):
                raise GenerationError('GENERATION_CONFIG_MISMATCH','Gateway does not support the requested inference contract') from error
            allowed={'TOKEN_LIMIT_EXCEEDED','INVALID_REQUEST','INVALID_GENERATION','EMPTY_OUTPUT','GENERATION_TIMEOUT',
                     'OUTPUT_LIMIT_REACHED','INCOMPLETE_GENERATION','OUT_OF_MEMORY','GENERATION_BUSY'}
            raise GenerationError(code if isinstance(code,str) and code in allowed else 'GENERATION_UNAVAILABLE',
                                  'Remote completion failed') from error
        except (TimeoutError,URLError) as error:
            timed_out=isinstance(error,TimeoutError) or isinstance(getattr(error,'reason',None),TimeoutError)
            raise GenerationError('GENERATION_TIMEOUT' if timed_out else 'GENERATION_UNAVAILABLE','Remote completion unavailable') from error
        except Exception as error:
            raise GenerationError('GENERATION_UNAVAILABLE','Invalid remote completion response') from error

    def count_tokens(self,messages):
        key=prompt_digest(messages)
        if key not in self._counts:
            count=self._rpc('count_tokens',messages,{})['count']
            if type(count) is not int or not 0<count<=self.config.max_input_tokens:
                raise GenerationError('INVALID_GENERATION','Invalid tokenizer result')
            if len(self._counts)>=64:self._counts.clear()
            self._counts[key]=count
        return self._counts[key]

    def generate(self,messages,*,max_new_tokens=None,timeout_seconds=None,json_schema=None,output_regex=None):
        left=self.deadline-monotonic()
        timeout=min(timeout_seconds if timeout_seconds is not None else self.config.timeout_seconds,left)
        if timeout<=0:raise GenerationError('GENERATION_TIMEOUT','Generation deadline expired')
        options=dict(timeout_seconds=timeout)
        if max_new_tokens is not None:options['max_new_tokens']=max_new_tokens
        if json_schema is not None:options['json_schema']=json_schema
        if output_regex is not None:options['output_regex']=output_regex
        value=self._rpc('generate',messages,options)['output']
        try:
            if set(value)!={'text','usage','finish_reason','model_id','revision','config_hash','load_seconds','generation_seconds','elapsed_seconds'}:
                raise ValueError('Output fields')
            usage=TokenUsage(**value['usage'])
            if (value['model_id']!=self.config.model_id or value['revision']!=self.config.revision or value['finish_reason']!='eos'
                    or not isinstance(value['text'],str) or len(value['text'])>131072
                    or type(usage.input_tokens) is not int or not 0<usage.input_tokens<=self.config.max_input_tokens
                    or type(usage.output_tokens) is not int or not 0<usage.output_tokens<=(max_new_tokens or self.config.max_new_tokens)):
                raise ValueError('Output identity or usage')
            for key in ('load_seconds','generation_seconds','elapsed_seconds'):
                if type(value[key]) not in (int,float) or not math.isfinite(value[key]) or value[key]<0:
                    raise ValueError('Output timing')
            # Receipt binds the actual GPU/model; the BE pipeline has a device-neutral logical provider.
            return ModelOutput(value['text'],usage,'eos',self.config.model_id,self.config.revision,self.config.fingerprint(),
                               value['load_seconds'],value['generation_seconds'],value['elapsed_seconds'])
        except (ValueError,TypeError,KeyError) as error:
            raise GenerationError('INVALID_GENERATION','Invalid model output') from error
