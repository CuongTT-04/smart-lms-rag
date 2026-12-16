"""Small authenticated notebook gateway. Authorization/retrieval stay in Django.

Standard library only at import time so this module can be embedded in a cell.
Never expose without TLS (the notebook uses an ngrok HTTPS tunnel).
"""
import hmac
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from time import monotonic


def public_exercise(value):
    if value is None:
        return None
    from apps.ai.rag import ExerciseContext
    if not isinstance(value, dict) or set(value) - {'assessment_id', 'title', 'description', 'kind', 'question'}:
        raise ValueError('Only visible exercise fields are allowed')
    question = value.get('question')
    if value.get('kind') == 'QUIZ':
        if not isinstance(question, dict) or set(question) - {'id', 'prompt', 'choices'}:
            raise ValueError('Invalid visible question')
        choices = question.get('choices', [])
        if not isinstance(choices, list) or any(not isinstance(c, dict) or set(c) != {'id', 'text'} for c in choices):
            raise ValueError('Invalid visible choices')
        return ExerciseContext(exercise_id=f"{value['assessment_id']}:{question['id']}",
            question=question['prompt'], choices=tuple(c['text'] for c in choices))
    if value.get('kind') != 'TEXT' or question is not None:
        raise ValueError('Invalid exercise')
    return ExerciseContext(exercise_id=value['assessment_id'],
        question='\n'.join(p for p in (value.get('title'), value.get('description')) if p))


def start_gateway(pipeline, token, public_config, *, port=8765, identity_provider=None, handler_wrapper=None):
    if not isinstance(token, str) or len(token) < 32 or not token.isascii() or any(c.isspace() for c in token):
        raise ValueError('Use a random ASCII token of at least 32 characters')
    pipelines = tuple(pipeline) if isinstance(pipeline, (list, tuple)) else (pipeline,)
    if not pipelines or len({id(item) for item in pipelines}) != len(pipelines) or any(
            not callable(getattr(item, 'generate_answer', None)) for item in pipelines):
        raise ValueError('Provide distinct initialized pipelines')
    locks = [Lock() for _ in pipelines]
    guard = Lock()
    cursor = 0
    draining = False

    def acquire():
        nonlocal cursor
        with guard:
            if not draining:
                for offset in range(len(pipelines)):
                    index = (cursor + offset) % len(pipelines)
                    if locks[index].acquire(blocking=False):
                        cursor = (index + 1) % len(pipelines)
                        return index
        return None

    def busy_count():
        return sum(lock.locked() for lock in locks)

    def wait_idle(timeout=110):
        nonlocal draining
        with guard:
            draining = True
        deadline = monotonic() + timeout
        acquired = []
        try:
            for lock in locks:
                if not lock.acquire(timeout=max(0, deadline - monotonic())):
                    return False
                acquired.append(lock)
            return True
        finally:
            for lock in acquired:
                lock.release()

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(100)

        def log_message(self, *args):
            pass  # No tokens, prompts, paths or answers in HTTP access logs.

        def reply(self, status, data):
            body = json.dumps(data, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def authorized(self):
            provided = self.headers.get('Authorization', '').encode('utf-8')
            if not hmac.compare_digest(provided, ('Bearer ' + token).encode('ascii')):
                self.reply(401, {'code': 'UNAUTHORIZED'})
                return False
            return True

        def do_GET(self):
            if self.authorized():
                if self.path == '/health':
                    count = busy_count()
                    identity = {}
                    if identity_provider is not None:
                        try:
                            identity['serving'] = identity_provider()
                        except Exception:
                            return self.reply(503, {'ready': False, 'code': 'SERVING_IDENTITY_INVALID'})
                    self.reply(200, {'ready': not draining, 'busy': count == len(pipelines),
                        'replicas': len(pipelines), 'in_flight': count, 'config': public_config,
                        **identity,
                        'capabilities': ['completion_v1', 'legacy_generate_v1', 'diagnosed_hint_v1', 'staged_hint_v1', 'chat_history_v1', 'general_knowledge_v1', 'general_history_v1', 'validation_details_v1', 'citation_retry_v1', 'inline_citations_v1', 'structured_citations_v1', 'qa_completeness_v1', 'qa_atomic_evidence_v1', 'qa_source_descriptions_v1', 'qa_source_selection_v1', 'coherent_summary_v1', 'summary_topic_paragraphs_v1', 'summary_validation_details_v1', 'summary_text_grammar_v1', 'summary_json_quotes_v1']})
                else:
                    self.reply(404, {'code': 'NOT_FOUND'})

        def do_POST(self):
            if not self.authorized():
                return
            if self.path == '/completion':
                return self.completion_request()
            if self.path == '/summary':
                return self.summary_request()
            if self.path != '/generate':
                return self.reply(404, {'code': 'NOT_FOUND'})
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if self.headers.get('Transfer-Encoding') or not 0 < length <= 1024 * 1024:
                    return self.reply(413, {'code': 'REQUEST_TOO_LARGE'})
                data = json.loads(self.rfile.read(length))
                required = {'question', 'mode', 'contexts', 'exercise', 'config'}
                if not isinstance(data, dict) or not required.issubset(data):
                    raise ValueError('Invalid fields')
                if set(data) - required - {'history', 'history_protocol', 'tutoring'}:
                    return self.reply(400, {'code': 'UNSUPPORTED_FIELDS'})
                if 'tutoring' in data:
                    from apps.ai.rag.tutoring import validate_tutoring
                    validate_tutoring(data['tutoring'])
                    if data['mode'] != 'hint' or data['exercise'] is None or 'history' in data or 'history_protocol' in data:
                        raise ValueError('Invalid tutoring mode')
                has_history = 'history' in data or 'history_protocol' in data
                if has_history:
                    from apps.ai.rag.conversation import validate_history
                    if data.get('history_protocol') != 'chat_history_v1' or data.get('mode') not in ('qa', 'general') or data.get('exercise') is not None:
                        raise ValueError('Invalid memory protocol')
                    try:
                        validate_history(data.get('history'))
                    except Exception as exc:
                        raise ValueError('Invalid history') from exc
                if data['config'] != public_config:
                    return self.reply(409, {'code': 'CONFIG_MISMATCH'})
                if (not isinstance(data['question'], str) or not 0 < len(data['question']) <= 8000
                        or data['mode'] not in ('qa', 'hint', 'general') or not isinstance(data['contexts'], list)
                        or len(data['contexts']) > 100):
                    raise ValueError('Invalid request')
                if data['mode'] == 'general' and (data['contexts'] or data['exercise'] is not None or 'tutoring' in data):
                    raise ValueError('Invalid general mode request')
                exercise = public_exercise(data['exercise'])
            except (ValueError, TypeError, KeyError, UnicodeError):
                return self.reply(400, {'code': 'INVALID_REQUEST'})
            index = acquire()
            if index is None:
                return self.reply(429, {'code': 'GENERATION_BUSY'})
            try:
                arguments = dict(question=data['question'], mode=data['mode'], contexts=data['contexts'], exercise=exercise)
                if has_history:
                    arguments['history'] = data['history']
                if 'tutoring' in data:
                    arguments['tutoring'] = data['tutoring']
                result = pipelines[index].generate_answer(**arguments)
                used = list(result.trace.used_source_ids)
                output = result.to_dict()
                if any(ref['source_id'] not in used for ref in output['references']):
                    return self.reply(503, {'code': 'INVALID_GENERATION', 'reason': 'UNKNOWN_CITATION'})
                envelope = {'output': output, 'used_source_ids': used}
                if has_history:
                    memory = getattr(result.trace, 'memory', None)
                    if not isinstance(memory, dict) or memory.get('protocol') != 'chat_history_v1':
                        return self.reply(503, {'code': 'INVALID_GENERATION'})
                    envelope['memory'] = memory
                self.reply(200, envelope)
            except Exception as exc:
                from apps.ai.rag.citations import VALIDATION_REASONS
                code = getattr(exc, 'code', 'GENERATION_UNAVAILABLE')
                reason = getattr(exc, 'validation_reason', None)
                if code == 'EMPTY_OUTPUT':
                    code, reason = 'INVALID_GENERATION', 'EMPTY_OUTPUT'
                safe = code if code in {'INVALID_REQUEST', 'INVALID_GENERATION', 'GENERATION_TIMEOUT',
                    'OUTPUT_LIMIT_REACHED', 'INCOMPLETE_GENERATION', 'OUT_OF_MEMORY'} else 'GENERATION_UNAVAILABLE'
                payload = {'code': safe}
                if safe == 'INVALID_GENERATION' and isinstance(reason, str) and reason in VALIDATION_REASONS:
                    payload['reason'] = reason
                self.reply(400 if safe == 'INVALID_REQUEST' else 503, payload)
            finally:
                locks[index].release()

        def completion_request(self):
            # Share the SAME admission locks and replica objects as legacy chat/summary.
            from dataclasses import asdict
            import re
            from apps.ai.completion_gateway import PROTOCOL, compute_config, prompt_digest, validate_options
            try:
                config = compute_config(public_config)
            except (KeyError, TypeError):
                return self.reply(409, {'code': 'CONFIG_MISMATCH'})
            replicas = pipelines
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


        def summary_request(self):
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if self.headers.get('Transfer-Encoding') or not 0 < length <= 1024 * 1024:
                    return self.reply(413, {'code': 'REQUEST_TOO_LARGE'})
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict) or set(data) != {'phase', 'records', 'config'}:
                    raise ValueError('Invalid summary request')
                if data['config'] != public_config:
                    return self.reply(409, {'code': 'CONFIG_MISMATCH'})
            except (ValueError, TypeError, UnicodeError):
                return self.reply(400, {'code': 'INVALID_REQUEST'})
            index = acquire()
            if index is None:
                return self.reply(429, {'code': 'GENERATION_BUSY'})
            try:
                from apps.ai.rag.summary import step
                result = step(pipelines[index].provider, data['phase'], data['records'])
                self.reply(200, result)
            except Exception as error:
                from apps.ai.rag.summary import VALIDATION_REASONS
                code = getattr(error, 'code', 'GENERATION_UNAVAILABLE')
                safe = code if code in {'INVALID_REQUEST', 'INVALID_GENERATION', 'GENERATION_TIMEOUT',
                    'OUTPUT_LIMIT_REACHED', 'INCOMPLETE_GENERATION', 'OUT_OF_MEMORY'} else 'GENERATION_UNAVAILABLE'
                payload = {'code': safe}
                reason = getattr(error, 'validation_reason', None)
                if safe == 'INVALID_GENERATION' and isinstance(reason, str) and reason in VALIDATION_REASONS:
                    payload['reason'] = reason
                self.reply(400 if safe == 'INVALID_REQUEST' else 503, payload)
            finally:
                locks[index].release()

    server = ThreadingHTTPServer(('127.0.0.1', port), handler_wrapper(Handler) if handler_wrapper else Handler)
    server.daemon_threads = True
    server.wait_idle = wait_idle
    server.busy_count = busy_count
    server.service_thread = Thread(target=server.serve_forever, daemon=True)
    server.service_thread.start()
    return server
