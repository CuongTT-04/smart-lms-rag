"""Request-scoped LoRA switching; keep both existing GPU replicas and gateway checks."""
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from threading import RLock

PROFILES = ('base_rag', 'tuned_rag')
REQUEST_PROFILE = ContextVar('ohayo_model_profile', default='tuned_rag')
REQUEST_DEVICE = ContextVar('ohayo_model_device', default=None)


def freeze_for_serving(model):
    """Normalize inference flags without replacing or updating parameter values."""
    model.eval()
    for parameter in model.parameters():
        parameter.requires_grad_(False)
    if model.training or any(parameter.requires_grad for parameter in model.parameters()):
        raise RuntimeError('Khong the dua model ve che do suy luan dong bang.')


@contextmanager
def inference_adapter_disabled(model):
    # PEFT may re-enable requires_grad when restoring the active adapter.
    freeze_for_serving(model)
    try:
        with model.disable_adapter():
            freeze_for_serving(model)
            yield
    finally:
        freeze_for_serving(model)


def profile_public_config(service, token):
    import json
    from urllib.request import Request, urlopen
    if service['thread_alive']():
        with urlopen(Request('http://127.0.0.1:8765/health',
                    headers={'Authorization':'Bearer '+token}), timeout=10) as response:
            service['last_public_config'] = json.load(response)['config']
    if 'last_public_config' not in service:
        raise RuntimeError('Khong tim thay cau hinh dich vu da xac minh.')
    return service['last_public_config']


def pause_profile_service(service):
    server = service['server']
    if service['thread_alive']():
        server.shutdown()
    try:
        idle = server.wait_idle(timeout=15)
    finally:
        server.server_close()
        service['paused'] = True
    if not idle:
        raise RuntimeError('Dang doi yeu cau cu. Doi hoan tat roi chay lai cell; khong restart GPU.')


class ProfileReplica:
    def __init__(self, pipelines, disable_adapter, validate):
        if set(pipelines) != set(PROFILES):
            raise ValueError('Provide base and tuned pipelines')
        self.pipelines = pipelines
        self.disable_adapter = disable_adapter
        self.validate = validate
        self.device = getattr(getattr(pipelines['tuned_rag'].provider, 'config', None), 'device', None)
        self._lock = RLock()
        self._state_lock = RLock()
        self.active_profile = None
        self.healthy = True

    @contextmanager
    def using(self, profile):
        if profile not in PROFILES:
            raise ValueError('Unknown model profile')
        with self._lock:
            with self._state_lock:
                if not self.healthy:
                    raise RuntimeError('Adapter state needs verification')
                self.validate('tuned_rag')
                context = self.disable_adapter() if profile == 'base_rag' else nullcontext()
                entered = False
                try:
                    context.__enter__()
                    entered = True
                    self.validate(profile)
                    self.active_profile = profile
                except BaseException:
                    if entered:
                        context.__exit__(None, None, None)
                    self.validate('tuned_rag')
                    raise
            try:
                REQUEST_DEVICE.set(self.device)
                yield self.pipelines[profile]
            finally:
                with self._state_lock:
                    try:
                        context.__exit__(None, None, None)
                        self.validate('tuned_rag')
                    except BaseException:
                        self.healthy = False
                        raise
                    finally:
                        self.active_profile = None

    def generate_answer(self, **kwargs):
        with self.using(REQUEST_PROFILE.get()) as pipeline:
            return pipeline.generate_answer(**kwargs)

    @property
    def provider(self):
        # Summary's count/generate calls share the replica lock with ordinary chat.
        return ProfileProvider(self, REQUEST_PROFILE.get())

    def snapshot(self):
        with self._state_lock:
            if not self.healthy:
                raise RuntimeError('Adapter state needs verification')
            self.validate(self.active_profile or 'tuned_rag')
            return dict(active_request_profile=self.active_profile, adapter_state_verified=True)


class ProfileProvider:
    def __init__(self, replica, profile):
        self.replica, self.profile = replica, profile
        self.config = getattr(replica.pipelines[profile].provider, 'config', None)

    def count_tokens(self, messages):
        with self.replica.using(self.profile) as pipeline:
            return pipeline.provider.count_tokens(messages)

    def generate(self, messages=None, *, max_new_tokens=None, timeout_seconds=None, json_schema=None, output_regex=None):
        kwargs = {key:value for key,value in dict(max_new_tokens=max_new_tokens, timeout_seconds=timeout_seconds,
                  json_schema=json_schema, output_regex=output_regex).items() if value is not None}
        with self.replica.using(self.profile) as pipeline:
            return pipeline.provider.generate(messages, **kwargs) if messages is not None else pipeline.provider.generate(**kwargs)


def profile_handler(handler):
    class ProfileHandler(handler):
        def do_POST(self):
            if not self.authorized():
                return
            profile = self.headers.get('X-OHAYO-Model-Profile', 'tuned_rag')
            if profile not in PROFILES:
                return self.reply(400, {'code': 'INVALID_MODEL_PROFILE'})
            self.requested_model_profile = profile
            context = REQUEST_PROFILE.set(profile)
            device_context = REQUEST_DEVICE.set(None)
            try:
                return super().do_POST()
            finally:
                REQUEST_PROFILE.reset(context)
                REQUEST_DEVICE.reset(device_context)

        def end_headers(self):
            profile = getattr(self, 'requested_model_profile', None)
            if profile in PROFILES:
                self.send_header('X-OHAYO-Model-Profile', profile)
            device = REQUEST_DEVICE.get()
            if device in ('cuda:0', 'cuda:1'):
                self.send_header('X-OHAYO-Device', device)
            return super().end_headers()

        def reply(self, status, data):
            if self.path == '/health' and status == 200:
                data = {**data, 'model_profiles':list(PROFILES), 'default_model_profile':'tuned_rag',
                        'capabilities':[*data['capabilities'], 'model_profiles_v1']}
            return super().reply(status, data)

    return ProfileHandler


def load_profile_bundle(bundle, root, alias, include_rag=True):
    import hashlib
    import importlib
    from pathlib import Path, PurePosixPath
    import sys
    files, inventory = bundle['files'], bundle['manifest']['files']
    if set(files) != set(inventory) or sum(len(s.encode()) for s in files.values()) > 8*1024**2:
        raise ValueError('Source inventory mismatch')
    root = Path(root)
    for name, content in files.items():
        relative = PurePosixPath(name)
        if (not name.startswith('backend/apps/') or relative.is_absolute() or '..' in relative.parts
                or '\\' in name or not name.endswith('.py')
                or hashlib.sha256(content.encode()).hexdigest() != inventory[name]):
            raise ValueError('Unsafe or changed source file')
        compile(content, name, 'exec')
    # Isolated imports preserve the original serving modules and loaded GPU objects.
    for name, content in files.items():
        relative = Path(alias)/Path(name).relative_to('backend/apps')
        destination = root/relative
        if not destination.resolve().is_relative_to(root.resolve()) or destination.is_symlink():
            raise ValueError('Unsafe source destination')
        destination.parent.mkdir(parents=True, exist_ok=True)
        transformed = content.replace('apps.ai', alias+'.ai')
        if destination.exists() and destination.read_text(encoding='utf-8') != transformed:
            raise ValueError('Previously installed source changed')
        destination.write_text(transformed, encoding='utf-8')
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    importlib.invalidate_caches()
    return importlib.import_module(alias+'.ai.providers.adapters'), importlib.import_module(alias+'.ai.rag') if include_rag else None


def install_profiles(notebook, bundle, gateway_source, signature):
    import hashlib
    import json
    import os
    from dataclasses import asdict
    from pathlib import Path
    from urllib.request import Request, urlopen
    import importlib

    service = notebook.get('_ohayo_service')
    providers = notebook.get('_ohayo_dual_providers')
    if not service or not providers or len(providers) != 2 or any(p._runtime is None for p in providers):
        raise RuntimeError('Chay cell khoi dong Noob T4 x2 truoc, roi chay rieng cell mo rong nay.')
    if service.get('profile_signature') == signature and service['thread_alive']():
        return notebook['_ohayo_profile_state']
    old_server = service['server']
    if not hasattr(old_server, 'busy_count') or old_server.busy_count():
        raise RuntimeError('Dang co yeu cau AI. Doi hoan tat, khong restart, roi chay lai cell nay.')
    for provider in providers:
        identity = provider.serving_identity()
        if (identity['arm'] != 'tuned_rag' or identity['adapter_sha256'] != notebook['EXPECTED_ADAPTER_SHA256']
                or not identity['tensor_values_match'] or identity['trainable_parameters'] != 0):
            raise RuntimeError('Model Noob hien tai chua duoc xac minh.')
    api_token = os.environ.get('OHAYO_INFERENCE_TOKEN')
    if not api_token:
        from kaggle_secrets import UserSecretsClient
        api_token = UserSecretsClient().get_secret('OHAYO_INFERENCE_TOKEN')
    public = profile_public_config(service, api_token)
    # Stop admission and wait for existing calls before touching inference flags.
    pause_profile_service(service)
    original_ids = [id(p._runtime[0]) for p in providers]
    alias = 'ohayo_profiles_'+signature[:12]
    root = Path('/kaggle/working')/alias
    adapters, rag = load_profile_bundle(bundle, root, alias)
    base_module = importlib.import_module(alias+'.ai.providers.base')
    local_module = importlib.import_module(alias+'.ai.providers.local')
    from peft.tuners.lora import LoraLayer

    replicas, audits = [], []
    for original in providers:
        config = base_module.ModelConfig(**asdict(original.config))
        model, tokenizer, torch = original._runtime
        freeze_for_serving(model)
        # Verify saved adapter/config, then attach views to the SAME loaded tensors.
        adapters.validate_adapter(original.adapter_path, original.adapter_sha256, config)
        adapters.check_active_adapter(model)
        local_module.LocalModelProvider(config)._check_runtime(model, tokenizer, torch, check_identity=False)
        views = {}
        for profile, cls in [('base_rag', adapters.TrainingTokenizerProvider), ('tuned_rag', adapters.AdapterModelProvider)]:
            view = cls(config, adapter_path=original.adapter_path, adapter_sha256=original.adapter_sha256)
            view._runtime = original._runtime
            view._borrowed_runtime = True
            view.training_tokenizer_sha256 = original.training_tokenizer_sha256
            view.tokenizer_audit = original.tokenizer_audit
            if profile == 'tuned_rag':
                view.adapter_audit = dict(original.adapter_audit)
            views[profile] = rag.RAGPipeline(view, rag.GenerationConfig(model=config, prompt_version=public['prompt_version']))
        layers = [layer for layer in model.modules() if isinstance(layer, LoraLayer)]

        def validate(profile, model=model, layers=layers):
            if profile == 'tuned_rag':
                adapters.check_active_adapter(model)
            elif (not layers or any(not layer.disable_adapters or layer.merged_adapters for layer in layers)):
                raise RuntimeError('Base request still has an active or merged adapter')

        replica = ProfileReplica(views, lambda model=model: inference_adapter_disabled(model), validate)
        # Real state preflight, no new model allocation and no generation here.
        with replica.using('base_rag'):
            pass
        with replica.using('tuned_rag'):
            pass
        replicas.append(replica)
        audits.append(dict(original.adapter_audit))
    if original_ids != [id(r.pipelines['base_rag'].provider._runtime[0]) for r in replicas]:
        raise RuntimeError('Loaded model objects changed')
    code = gateway_source.replace('apps.ai', alias+'.ai')
    gateway = {}
    exec(compile(code, 'ohayo-profile-gateway', 'exec'), gateway)

    def identity():
        return dict(arm='switchable_rag', default_profile='tuned_rag', model_profiles=list(PROFILES),
            replicas=[dict(audit, arm='switchable_rag', **replica.snapshot()) for replica,audit in zip(replicas,audits)],
            package_sha256=notebook['SERVING_PACKAGE_SHA256'],
            gateway_sha256=hashlib.sha256(code.encode()).hexdigest(), extension_sha256=signature,
            base_equivalence='ADAPTER_DISABLED_NOT_INDEPENDENT_RELOAD_TEST')

    try:
        server = gateway['start_gateway'](replicas, api_token, public,
            identity_provider=identity, handler_wrapper=profile_handler)
    except Exception:
        # Original source/modules stayed intact, so restore the old gateway on bind failure.
        legacy = {}
        exec(notebook['OHAYO_GATEWAY_SOURCE'], legacy)
        from apps.ai.rag import RAGPipeline, GenerationConfig
        old_pipelines=[RAGPipeline(p, GenerationConfig(model=p.config, prompt_version=public['prompt_version'])) for p in providers]
        restored=legacy['start_gateway'](old_pipelines, api_token, public,
            identity_provider=notebook.get('_ohayo_serving_identity'))
        service.update(server=restored, thread_alive=restored.service_thread.is_alive)
        raise
    service.update(server=server, thread_alive=server.service_thread.is_alive, profile_signature=signature, paused=False)
    state = dict(service=service, replicas=replicas, config=public, token=api_token, signature=signature,
                 model_objects_preserved=True)
    notebook['_ohayo_profile_state'] = state
    return state


def smoke_profiles(state):
    """Real GPU smoke; failures stay failures, and raw output is saved privately."""
    import json
    import time
    from pathlib import Path
    from datetime import datetime, timezone
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError
    from concurrent.futures import ThreadPoolExecutor
    source = dict(source_id='S1', chunk_id='profile-smoke-alu',
        document_id='11111111-1111-4111-8111-111111111111', version_id='22222222-2222-4222-8222-222222222222',
        document_title='Kiem thu ALU', page_number=23,
        text='ALU có 2 cổng IN để nhận đầu vào từ các thanh ghi và 1 cổng OUT được nối với bus trong để gửi kết quả tới các thanh ghi.')
    report = dict(status='MODEL_PROFILE_SMOKE_FAILED', extension_sha256=state['signature'],
                  scope='Synthetic serving smoke, not full LMS acceptance or independent Base equivalence', cases=[])

    def call(profile, case, path, payload):
        print('PROFILE_TEST:', profile, case, flush=True)
        request = Request('http://127.0.0.1:8765'+path, data=json.dumps(payload,ensure_ascii=False).encode(),
            headers={'Authorization':'Bearer '+state['token'], 'Content-Type':'application/json', 'X-OHAYO-Model-Profile':profile})
        started=time.monotonic()
        try:
            with urlopen(request, timeout=110) as response:
                result=json.load(response)
                status=response.status
                acknowledged=response.headers.get('X-OHAYO-Model-Profile')
                device=response.headers.get('X-OHAYO-Device')
        except HTTPError as error:
            status=error.code
            result=json.loads(error.read(16384))
            acknowledged=error.headers.get('X-OHAYO-Model-Profile')
            device=error.headers.get('X-OHAYO-Device')
        except Exception as error:
            status, result, acknowledged, device=None,dict(error_type=type(error).__name__),None,None
        row=dict(profile=profile,case=case,http=status,result=result,
                 acknowledged_profile=acknowledged,device=device,seconds=round(time.monotonic()-started,3))
        output=result.get('output',{})
        valid=status==200 and acknowledged==profile
        if case=='summary':
            valid=valid and result.get('protocol')=='coherent_summary_v1' and bool(result.get('paragraphs'))
        else:
            valid=valid and output.get('status')=='ANSWERED' and bool(output.get('answer','').strip())
            if case in ('qa','memory'):
                valid=valid and output.get('references')==[{'label':1,'source_id':'S1'}]
                if case=='qa':
                    text=output.get('answer','')
                    valid=valid and 'ALU' in text and '2' in text and '1' in text
                else:
                    valid=valid and result.get('memory',{}).get('turns_used',0)>0 and 'thanh ghi' in output.get('answer','').lower()
            else:
                valid=valid and output.get('references')==[] and result.get('used_source_ids')==[]
        row['passed']=bool(valid)
        print('PROFILE_RESULT:',profile,case,'PASS' if valid else 'FAIL','HTTP',status,flush=True)
        return row

    for profile in PROFILES:
        qa=dict(question='ALU có mấy cổng vào và cổng ra?',mode='qa',contexts=[source],exercise=None,
                config=state['config'],history=[],history_protocol='chat_history_v1')
        first=call(profile,'qa','/generate',qa);report['cases'].append(first)
        if first['passed']:
            history=[dict(question=qa['question'],answer=first['result']['output']['answer'])]
            report['cases'].append(call(profile,'memory','/generate',dict(qa,question='Nó nhận đầu vào từ đâu?',history=history)))
        else:
            report['cases'].append(dict(profile=profile,case='memory',passed=False,blocked_by='QA_SEED_FAILED'))
        general=dict(question='Giải thích ngắn thuật toán merge sort bằng tiếng Việt.', mode='general',
                     contexts=[],exercise=None,config=state['config'])
        report['cases'].append(call(profile,'general','/generate',general))
        report['cases'].append(call(profile,'summary','/summary',dict(phase='map',config=state['config'],
                     records=[dict(id='B1',source_id='S1',text=source['text'])])))
    # Two simultaneous requests use separate replica locks and acknowledge their own profile.
    with ThreadPoolExecutor(2) as pool:
        futures=[pool.submit(call,profile,'parallel_general','/generate',dict(question='Thuật toán merge sort là gì?',
                 mode='general',contexts=[],exercise=None,config=state['config'])) for profile in PROFILES]
        report['cases'].extend(f.result() for f in futures)
    for replica in state['replicas']:
        replica.snapshot()
    report['parallel_used_two_gpus'] = {row.get('device') for row in report['cases'] if row['case']=='parallel_general'} == {'cuda:0','cuda:1'}
    if all(row['passed'] for row in report['cases']) and report['parallel_used_two_gpus']:
        report['status']='MODEL_PROFILE_SMOKE_PASSED'
    target=Path('/kaggle/working')/('ohayo-model-profiles-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(report['status'], '| private report:', target, flush=True)
    return report, target
