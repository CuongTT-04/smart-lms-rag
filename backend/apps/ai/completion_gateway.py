"""Compute-only, authenticated RPC. Prompts, RAG, retries and parsing belong to BE."""
from dataclasses import asdict
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import re
from threading import Lock, Thread
from time import monotonic

PROTOCOL = 'completion_v1'
COMPUTE_KEYS = ('model', 'revision', 'max_input_tokens', 'max_output_tokens', 'timeout_seconds', 'temperature')


def compute_config(config):
    return {key:config[key] for key in COMPUTE_KEYS}


def prompt_digest(messages):
    return hashlib.sha256(json.dumps(messages,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def validate_options(options, config):
    if not isinstance(options,dict) or set(options)-{'max_new_tokens','timeout_seconds','json_schema','output_regex'}:
        raise ValueError('Invalid generation options')
    limit=options.get('max_new_tokens',config['max_output_tokens'])
    timeout=options.get('timeout_seconds',config['timeout_seconds'])
    if type(limit) is not int or not 1<=limit<=config['max_output_tokens']:
        raise ValueError('Invalid output limit')
    if type(timeout) not in (int,float) or not math.isfinite(timeout) or not 0<timeout<=config['timeout_seconds']:
        raise ValueError('Invalid deadline')
    pattern=options.get('output_regex')
    if pattern is not None:
        if not isinstance(pattern,str) or len(pattern)>20000:
            raise ValueError('Invalid regex size')
        re.compile(pattern)
    schema=options.get('json_schema')
    if schema is not None:
        if not isinstance(schema,dict) or len(json.dumps(schema))>131072:
            raise ValueError('Invalid schema')
        nodes=[(schema,0)];count=0
        while nodes:
            value,depth=nodes.pop();count+=1
            if depth>16 or count>4096:
                raise ValueError('Schema too complex')
            if isinstance(value,dict):
                if any(key in value for key in ('$ref','$dynamicRef','$schema','$id')):
                    raise ValueError('External schema references are disabled')
                nodes.extend((child,depth+1) for child in value.values())
            elif isinstance(value,list):
                nodes.extend((child,depth+1) for child in value)
    return options


def start_completion_gateway(replicas, token, public_config, *, port=8765, identity_provider=None, handler_wrapper=None):
    if not isinstance(token,str) or len(token)<32 or not token.isascii() or any(c.isspace() for c in token):
        raise ValueError('Use a random ASCII token')
    replicas=tuple(replicas)
    if not replicas or len({id(r) for r in replicas})!=len(replicas):
        raise ValueError('Provide distinct replicas')
    config=compute_config(public_config)
    locks=[Lock() for _ in replicas];guard=Lock();cursor=0;draining=False

    def acquire():
        nonlocal cursor
        with guard:
            if not draining:
                for offset in range(len(replicas)):
                    index=(cursor+offset)%len(replicas)
                    if locks[index].acquire(blocking=False):
                        cursor=(index+1)%len(replicas)
                        return index
        return None

    def busy_count():return sum(lock.locked() for lock in locks)

    def wait_idle(timeout=15):
        nonlocal draining
        with guard:draining=True
        deadline=monotonic()+timeout;held=[]
        try:
            for lock in locks:
                if not lock.acquire(timeout=max(0,deadline-monotonic())):return False
                held.append(lock)
            return True
        finally:
            for lock in held:lock.release()

    class Handler(BaseHTTPRequestHandler):
        def setup(self):super().setup();self.connection.settimeout(100)
        def log_message(self,*args):pass
        def reply(self,status,data):
            body=json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
            self.send_response(status)
            self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            try:self.wfile.write(body)
            except (BrokenPipeError,ConnectionResetError):pass
        def authorized(self):
            valid=hmac.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+token).encode())
            if not valid:self.reply(401,{'code':'UNAUTHORIZED'})
            return valid
        def do_GET(self):
            if not self.authorized():return
            if self.path!='/health':return self.reply(404,{'code':'NOT_FOUND'})
            try:identity={'serving':identity_provider()} if identity_provider else {}
            except Exception:return self.reply(503,{'ready':False,'code':'SERVING_IDENTITY_INVALID'})
            return self.reply(200,dict(ready=not draining,replicas=len(replicas),in_flight=busy_count(),config=config,
                                      capabilities=[PROTOCOL],**identity))
        def do_POST(self):
            if not self.authorized():return
            if self.path!='/completion':return self.reply(404,{'code':'NOT_FOUND'})
            try:
                length=int(self.headers.get('Content-Length','0'))
                if self.headers.get('Transfer-Encoding') or not 0<length<=1024*1024:
                    return self.reply(413,{'code':'REQUEST_TOO_LARGE'})
                data=json.loads(self.rfile.read(length))
                if not isinstance(data,dict) or set(data)!={'protocol','action','model_profile','messages','prompt_sha256','config','options'}:
                    raise ValueError('Invalid fields')
                if data['protocol']!=PROTOCOL or data['action'] not in ('count_tokens','generate'):
                    raise ValueError('Invalid protocol/action')
                if data['model_profile']!=self.headers.get('X-OHAYO-Model-Profile','tuned_rag') or data['model_profile'] not in ('base_rag','tuned_rag'):
                    raise ValueError('Invalid model profile')
                if data['model_profile']!='tuned_rag' and handler_wrapper is None:
                    raise ValueError('Model switching is not installed')
                if data['config']!=config:return self.reply(409,{'code':'CONFIG_MISMATCH'})
                messages=data['messages']
                if not isinstance(messages,list) or not 1<=len(messages)<=66 or len(json.dumps(messages))>800000:
                    raise ValueError('Invalid messages')
                # Validate the transport shape; the trusted BE supplies the policy text.
                from apps.ai.providers.local import LocalModelProvider
                LocalModelProvider._messages(messages)
                if prompt_digest(messages)!=data['prompt_sha256']:raise ValueError('Changed messages')
                options=validate_options(data['options'],config)
                if data['action']=='count_tokens' and options:raise ValueError('Count does not accept generation options')
            except (ValueError,TypeError,KeyError,UnicodeError,re.error):
                return self.reply(400,{'code':'INVALID_REQUEST'})
            except Exception:
                return self.reply(400,{'code':'INVALID_REQUEST'})
            index=acquire()
            if index is None:return self.reply(429,{'code':'GENERATION_BUSY'})
            try:
                provider=replicas[index].provider
                receipt=dict(protocol=PROTOCOL,prompt_sha256=data['prompt_sha256'],model_profile=data['model_profile'],
                             model_id=provider.config.model_id,revision=provider.config.revision,device=provider.config.device)
                result=dict(protocol=PROTOCOL,action=data['action'],receipt=receipt)
                if data['action']=='count_tokens':
                    count=provider.count_tokens(messages)
                    if type(count) is not int or not 0<count<=config['max_input_tokens']:
                        raise ValueError('Invalid token count')
                    result['count']=count
                else:
                    output=provider.generate(messages,**options)
                    if (output.model_id!=config['model'] or output.revision!=config['revision']
                            or output.config_hash!=provider.config.fingerprint() or output.finish_reason!='eos'
                            or not isinstance(output.text,str) or len(output.text)>131072
                            or type(output.usage.input_tokens) is not int or type(output.usage.output_tokens) is not int
                            or not 0<output.usage.input_tokens<=config['max_input_tokens']
                            or not 0<output.usage.output_tokens<=options.get('max_new_tokens',config['max_output_tokens'])):
                        raise ValueError('Invalid model output')
                    result['output']=asdict(output)
                self.reply(200,result)
            except Exception as error:
                code=getattr(error,'code','GENERATION_UNAVAILABLE')
                safe=code if code in {'TOKEN_LIMIT_EXCEEDED','INVALID_REQUEST','INVALID_GENERATION','EMPTY_OUTPUT',
                     'GENERATION_TIMEOUT','OUTPUT_LIMIT_REACHED','INCOMPLETE_GENERATION','OUT_OF_MEMORY'} else 'GENERATION_UNAVAILABLE'
                self.reply(400 if safe in ('TOKEN_LIMIT_EXCEEDED','INVALID_REQUEST') else 503,{'code':safe})
            finally:locks[index].release()

    server=ThreadingHTTPServer(('127.0.0.1',port),handler_wrapper(Handler) if handler_wrapper else Handler)
    server.daemon_threads=True
    server.busy_count=busy_count;server.wait_idle=wait_idle
    server.service_thread=Thread(target=server.serve_forever,daemon=True);server.service_thread.start()
    return server
