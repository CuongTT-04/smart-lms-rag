"""Authenticated HTTPS transport for the existing W4 generator boundary."""
import json
import os
from urllib.error import HTTPError
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from apps.documents.exceptions import DocumentError
from .rag.errors import public_validation_error


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def summarize_step(*, phase, records, config, model_profile='tuned_rag'):
    """One bounded map/reduce operation; callers persist progress between requests."""
    try:
        url = os.environ['AI_INFERENCE_URL'].rstrip('/')
        parsed = urlsplit(url)
        token = os.environ['AI_INFERENCE_TOKEN']
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
                or parsed.query or parsed.fragment or parsed.path or len(token) < 32):
            raise ValueError('Invalid configuration')
        request = Request(url + '/summary', data=json.dumps(dict(phase=phase, records=records, config=config)).encode(),
            headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json',
                     'ngrok-skip-browser-warning': '1', 'X-OHAYO-Model-Profile': model_profile})
        with build_opener(NoRedirect()).open(request, timeout=min(config['timeout_seconds'] + 15, 100)) as response:
            if model_profile == 'base_rag' and response.headers.get('X-OHAYO-Model-Profile') != model_profile:
                raise DocumentError('GENERATION_CONFIG_MISMATCH', 'Notebook chưa hỗ trợ tóm tắt bằng Qwen gốc.', 503)
            raw = response.read(131073)
        if len(raw) > 131072:
            raise ValueError('Oversized summary')
        return json.loads(raw)
    except DocumentError:
        raise
    except HTTPError as error:
        if error.code in (404, 409):
            raise DocumentError('GENERATION_CONFIG_MISMATCH', 'Notebook chưa hỗ trợ tóm tắt mạch lạc hoặc cấu hình chưa khớp. Cần import notebook mới.', 503) from error
        if error.code == 429:
            raise DocumentError('GENERATION_BUSY', 'AI đang bận. Tiến trình tóm tắt chưa mất.', 429) from error
        from .rag.summary import VALIDATION_REASONS
        failure = DocumentError('SUMMARY_GENERATION_FAILED', 'Chưa tổng hợp được bản tóm tắt hoàn chỉnh. Vui lòng thử lại.', 503)
        try:
            body = json.loads(error.read(4096))
            code, reason = body.get('code'), body.get('reason')
            if code in {'INVALID_REQUEST', 'INVALID_GENERATION', 'GENERATION_TIMEOUT',
                        'OUTPUT_LIMIT_REACHED', 'INCOMPLETE_GENERATION', 'OUT_OF_MEMORY', 'GENERATION_UNAVAILABLE'}:
                failure.remote_code = code
            if code == 'INVALID_GENERATION' and isinstance(reason, str) and reason in VALIDATION_REASONS:
                failure.validation_reason = reason
        except (ValueError, TypeError, AttributeError):
            pass
        raise failure from error
    except (TimeoutError, URLError) as error:
        if isinstance(error, TimeoutError) or isinstance(getattr(error, 'reason', None), TimeoutError):
            raise DocumentError('GENERATION_TIMEOUT', 'Dịch vụ tóm tắt xử lý quá lâu. Vui lòng thử lại.', 503) from error
        raise DocumentError('GENERATION_UNAVAILABLE', 'Không kết nối được dịch vụ tóm tắt.', 503) from error
    except Exception as error:
        raise DocumentError('GENERATION_UNAVAILABLE', 'Không kết nối được dịch vụ tóm tắt.', 503) from error


def generate_answer(*, question, mode, contexts, exercise, config, history=None, tutoring=None, model_profile='tuned_rag', before_request=None, semantic_check=None):
    # QA policy lives in Django so a running notebook never freezes an old prompt/parser.
    # No fallback to /generate: an incompatible completion gateway must fail explicitly.
    if mode == 'qa':
        from .backend_inference import generate_answer as generate_qa
        return generate_qa(question=question, mode=mode, contexts=contexts, exercise=exercise,
                           config=config, history=history, tutoring=tutoring,
                           model_profile=model_profile, before_request=before_request, semantic_check=semantic_check)
    return _generate_legacy_answer(question=question, mode=mode, contexts=contexts, exercise=exercise,
                                   config=config, history=history, tutoring=tutoring,
                                   model_profile=model_profile, before_request=before_request)


def _generate_legacy_answer(*, question, mode, contexts, exercise, config, history=None, tutoring=None, model_profile='tuned_rag', before_request=None):
    if mode == 'hint' and tutoring is not None:
        from .natural_hints import generate_hint
        return generate_hint(question=question, contexts=contexts, exercise=exercise, config=config,
                             tutoring=tutoring, model_profile=model_profile, before_request=before_request)
    try:
        if before_request is not None:
            before_request()
        url = os.environ['AI_INFERENCE_URL'].rstrip('/')
        parsed = urlsplit(url)
        token = os.environ['AI_INFERENCE_TOKEN']
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
                or parsed.query or parsed.fragment or parsed.path not in ('', '/') or len(token) < 32):
            raise ValueError('Invalid remote configuration')
        payload = dict(question=question, mode=mode, contexts=contexts, exercise=exercise, config=config)
        if history is not None:
            payload.update(history=history, history_protocol='chat_history_v1')
        if tutoring is not None:
            payload['tutoring'] = tutoring
        body = json.dumps(payload).encode('utf-8')
        request = Request(url + '/generate', data=body, headers={
            'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json',
            'ngrok-skip-browser-warning': '1', 'X-OHAYO-Model-Profile': model_profile})
        with build_opener(NoRedirect()).open(request, timeout=min(config['timeout_seconds'] + 15, 100)) as response:
            if model_profile == 'base_rag' and response.headers.get('X-OHAYO-Model-Profile') != model_profile:
                raise DocumentError('GENERATION_CONFIG_MISMATCH', 'Notebook chưa hỗ trợ chuyển sang Qwen gốc.', 503)
            raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError('Oversized response')
        result = json.loads(raw)
        expected = {'output', 'used_source_ids'} | ({'memory'} if history is not None else set())
        if not isinstance(result, dict) or set(result) != expected:
            if history is not None:
                raise DocumentError('GENERATION_CONFIG_MISMATCH', 'Gateway chưa hỗ trợ context nhiều lượt. Cần chạy cell mới.', 503)
            raise ValueError('Invalid envelope')
        output, used = result['output'], result['used_source_ids']
        allowed = {context['source_id'] for context in contexts}
        if not isinstance(used, list) or not all(isinstance(item, str) and item in allowed for item in used):
            raise ValueError('Invalid prompt sources')
        if not isinstance(output, dict) or any(ref['source_id'] not in used for ref in output['references']):
            raise ValueError('Reference outside prompt')
        if history is not None:
            memory = result['memory']
            if (not isinstance(memory, dict) or set(memory) != {'protocol','turns_used','turns_dropped','history_tokens'}
                or memory['protocol'] != 'chat_history_v1' or any(type(memory[k]) is not int or memory[k]<0 for k in ('turns_used','turns_dropped','history_tokens'))
                or memory['turns_used']>4 or memory['history_tokens']>768 or memory['turns_used']+memory['turns_dropped']!=len(history)):
                raise ValueError('Invalid memory acknowledgment')
            return {**output, '_memory': memory}
        return output  # Existing services.map_output validates the complete public result.
    except DocumentError:
        raise
    except HTTPError as exc:
        try:
            failure = json.loads(exc.read(4096))
            remote = failure.get('code')
        except Exception:
            remote, failure = None, {}
        if not isinstance(remote, str):
            remote = None
        if exc.code == 503 and remote == 'INVALID_GENERATION':
            raise DocumentError(*public_validation_error(failure.get('reason'))) from exc
        errors = {
            (503, 'OUTPUT_LIMIT_REACHED'): ('OUTPUT_LIMIT_REACHED', 'Câu trả lời vượt giới hạn độ dài. Hãy thử câu hỏi cụ thể hơn.', 503),
            (503, 'INCOMPLETE_GENERATION'): ('INCOMPLETE_GENERATION', 'Mô hình chưa hoàn tất câu trả lời. Vui lòng thử lại.', 503),
            (503, 'GENERATION_TIMEOUT'): ('GENERATION_TIMEOUT', 'Mô hình xử lý quá lâu. Vui lòng thử lại.', 503),
            (503, 'OUT_OF_MEMORY'): ('OUT_OF_MEMORY', 'Dịch vụ AI thiếu bộ nhớ xử lý. Vui lòng thử lại sau.', 503),
            (429, 'GENERATION_BUSY'): ('GENERATION_BUSY', 'AI đang xử lý các yêu cầu khác. Vui lòng thử lại sau.', 429),
            (409, 'CONFIG_MISMATCH'): ('GENERATION_CONFIG_MISMATCH', 'Cấu hình backend và Kaggle chưa khớp.', 503),
        }
        if (exc.code, remote) in errors:
            raise DocumentError(*errors[(exc.code, remote)]) from exc
        if exc.code == 400:
            if remote == 'INVALID_REQUEST' and mode == 'general':
                raise DocumentError('GENERATION_CONFIG_MISMATCH', 'Notebook đang chạy chưa hỗ trợ kiến thức tổng quát. Cần cập nhật cell dịch vụ.', 503) from exc
            if remote == 'INVALID_REQUEST':
                raise DocumentError('INVALID_REQUEST', 'Yêu cầu không phù hợp với chính sách trợ lý.', 400) from exc
            if (history is not None or tutoring is not None) and remote in (None, 'UNSUPPORTED_FIELDS'):
                raise DocumentError('GENERATION_CONFIG_MISMATCH', 'Gateway chưa hỗ trợ context nhiều lượt hoặc cấu hình chưa khớp.', 503) from exc
            raise DocumentError('INVALID_REQUEST', 'Yêu cầu không phù hợp với chính sách trợ lý.', 400) from exc
        raise DocumentError('GENERATION_UNAVAILABLE', 'Dịch vụ AI chưa sẵn sàng. Vui lòng thử lại.', 503) from exc
    except (TimeoutError, URLError) as exc:
        if isinstance(exc, TimeoutError) or isinstance(getattr(exc, 'reason', None), TimeoutError):
            raise DocumentError('GENERATION_TIMEOUT', 'Dịch vụ AI xử lý quá lâu. Vui lòng thử lại.', 503) from exc
        raise DocumentError('GENERATION_UNAVAILABLE', 'Không kết nối được dịch vụ AI.', 503) from exc
    except Exception as exc:
        raise DocumentError('GENERATION_UNAVAILABLE', 'Không kết nối được dịch vụ AI.', 503) from exc
