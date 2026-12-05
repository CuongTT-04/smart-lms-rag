"""One-time private setup: read token without echo, fetch authenticated config.

Never takes the token on the command line or prints the token/response body.
Only writes local configuration after the authenticated health check succeeds.
"""
import argparse
import getpass
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

ROOT = Path(__file__).resolve().parents[1]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def validate_adapter_identity(health, expected_sha256):
    serving = health.get('serving', {})
    replicas = serving.get('replicas', [])
    expected_count = health.get('replicas')
    if (serving.get('arm') != 'tuned_rag' or type(expected_count) is not int or expected_count < 1
            or len(replicas) != expected_count or len({r.get('device') for r in replicas}) != expected_count
            or any(r.get('arm') != 'tuned_rag' or r.get('adapter_sha256') != expected_sha256
                   or r.get('active_adapter') != 'default' or r.get('tensor_values_match') is not True
                   or r.get('tokenizer_matches_training') is not True for r in replicas)):
        raise ValueError('Gateway does not serve the expected adapter on all replicas')


def update_env(path, changes):
    text = path.read_text(encoding='utf-8-sig') if path.exists() else ''
    lines = text.splitlines()
    pending = dict(changes)
    result = []
    for line in lines:
        key = line.split('=', 1)[0].strip() if '=' in line and not line.lstrip().startswith('#') else None
        if key in changes:
            if key in pending:
                result.append(key + '=' + pending.pop(key))
        else:
            result.append(line)
    result.extend(key + '=' + value for key, value in pending.items())
    path.write_text('\n'.join(result) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='Cau hinh API Kaggle bang token nhap kin tren may.')
    parser.add_argument('--url', required=True)
    parser.add_argument('--local', action='store_true', help='Duong dan config cho Django local thay vi Docker')
    parser.add_argument('--use-env-token', action='store_true', help='Dung token da luu trong .env, khong in token')
    parser.add_argument('--dual-gpu', action='store_true', help='Chi chap nhan gateway hai replica va profile 1024 token/90 giay')
    parser.add_argument('--chat-memory', action='store_true', help='Yeu cau gateway ho tro chat_history_v1 truoc khi ghi cau hinh')
    parser.add_argument('--expected-adapter-sha256', help='Kiem adapter dang hoat dong tren moi replica')
    parser.add_argument('--qa-rerank', choices=('0', '1'), help='Ghi co FAISS + rerank cho hoi dap')
    parser.add_argument('--check-only', action='store_true', help='Kiem gateway ma khong ghi cau hinh')
    parser.add_argument('--backend-pipeline', action='store_true', help='BE quan ly prompt/RAG; Kaggle chi completion_v1')
    args = parser.parse_args()
    if args.expected_adapter_sha256 and not re.fullmatch('[0-9a-f]{64}', args.expected_adapter_sha256):
        parser.error('Can SHA-256 adapter gom 64 ky tu hex thuong.')
    url = args.url.rstrip('/')
    parts = urlsplit(url)
    if (parts.scheme != 'https' or not parts.hostname or parts.username or parts.password
            or parts.path or parts.query or parts.fragment):
        parser.error('URL phai la HTTPS base URL, khong co /generate hoac token.')
    if args.use_env_token:
        from dotenv import dotenv_values
        token = dotenv_values(ROOT / '.env').get('AI_INFERENCE_TOKEN') or ''
    else:
        token = getpass.getpass('Nhap OHAYO_INFERENCE_TOKEN (khong hien ky tu): ')
    if len(token) < 32 or not token.isascii() or any(c.isspace() for c in token):
        parser.error('Token phai la ASCII >=32 ky tu, khong co khoang trang.')
    try:
        request = Request(url + '/health', headers={'Authorization': 'Bearer ' + token,
            'ngrok-skip-browser-warning': '1'})
        with build_opener(NoRedirect()).open(request, timeout=20) as response:
            raw = response.read(65537)
        if len(raw) > 65536:
            raise ValueError('Response too large')
        health = json.loads(raw)
        config = health['config']
        required = {'model', 'revision', 'prompt_version', 'max_input_tokens', 'max_output_tokens',
                    'timeout_seconds', 'temperature'}
        if args.backend_pipeline:
            required.remove('prompt_version')
            if ('completion_v1' not in health.get('capabilities',[])
                    or set(health.get('model_profiles',[]))!={'base_rag','tuned_rag'}):
                raise ValueError('Compute-only gateway/model profiles are not ready')
        if (health.get('ready') is not True or set(config) != required
                or config['model'] != 'Qwen/Qwen2.5-7B-Instruct'):
            raise ValueError('Invalid server config')
        if args.dual_gpu and (health.get('replicas') != 2 or config['max_output_tokens'] != 1024
                or config['max_input_tokens'] != 3584 or config['timeout_seconds'] != 90):
            raise ValueError('The two-GPU startup cell is not ready')
        if args.chat_memory and not args.backend_pipeline and 'chat_history_v1' not in health.get('capabilities', []):
            raise ValueError('Gateway does not support document conversation memory')
        if args.expected_adapter_sha256:
            identity_health=health
            if args.backend_pipeline:
                serving=health.get('serving',{})
                replicas=serving.get('replicas',[])
                if (serving.get('arm')!='switchable_rag' or serving.get('default_profile')!='tuned_rag'
                        or not replicas or any(not row.get('adapter_state_verified') or row.get('active_request_profile') is not None for row in replicas)):
                    raise ValueError('Switchable adapter states are not verified/idle')
                identity_health={**health,'serving':{**serving,'arm':'tuned_rag',
                    'replicas':[{**row,'arm':'tuned_rag'} for row in replicas]}}
            validate_adapter_identity(identity_health, args.expected_adapter_sha256)
    except Exception as exc:
        status = getattr(exc, 'code', None)
        label = str(status) if type(status) is int else type(exc).__name__
        print('Chua ghi cau hinh: health check that bai (' + label + '). Kiem tra URL, token va session Kaggle.')
        return 1
    if args.check_only:
        print('Gateway da qua kiem tra danh tinh/cau hinh yeu cau.')
        return 0
    target = ROOT / ('backend/config/ai/kaggle-dual-gpu.json' if args.dual_gpu
                     else 'backend/config/ai/w4-generation-kaggle.json')
    target.parent.mkdir(parents=True, exist_ok=True)
    if args.backend_pipeline:
        # Prompt version belongs to BE and is deliberately absent from GPU health/config matching.
        config={**config,'prompt_version':'bounded_guidance'}
    target.write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
    changes = {
        'AI_GENERATOR': 'apps.ai.backend_inference.generate_answer' if args.backend_pipeline else 'apps.ai.remote.generate_answer',
        'AI_GENERATION_CONFIG': str(target) if args.local else '/app/' + target.relative_to(ROOT).as_posix(),
        'AI_INFERENCE_URL': url,
        'AI_INFERENCE_TOKEN': token,
    }
    if args.qa_rerank is not None:
        changes['AI_QA_RERANK'] = args.qa_rerank
    update_env(ROOT / '.env', changes)
    print('Ket noi Kaggle thanh cong. Da luu config va token vao .env rieng tu; khong in token.')
    print('Can recreate backend de nhan env moi. Retrieval index/catalog van can preflight rieng.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
