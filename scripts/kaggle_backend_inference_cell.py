"""Warm-start compute-only gateway. No academic prompts or RAG parser in this cell."""
def completion_public_config(service,token):
    import json
    from urllib.request import Request,urlopen
    if service['thread_alive']():
        with urlopen(Request('http://127.0.0.1:8765/health',headers={'Authorization':'Bearer '+token}),timeout=10) as response:
            public=json.load(response)['config']
        service['last_public_config']=public
        return public
    if 'last_public_config' not in service:
        raise RuntimeError('Dich vu khoi dong chua san sang. Chay cell Noob truoc.')
    # A timed-out drain has no health listener; retries use the verified saved config.
    return service['last_public_config']


def pause_completion_service(service):
    server=service['server']
    if service['thread_alive']():server.shutdown()
    try:
        idle=server.wait_idle(timeout=15)
    finally:
        server.server_close()
        service['paused']=True
    if not idle:
        raise RuntimeError('Dang doi yeu cau cu ket thuc. Doi roi chay lai cell; khong restart, model van duoc giu.')


def install_completion_service(notebook,bundle,gateway_source,signature):
    import hashlib
    import importlib
    import json
    import os
    from dataclasses import asdict
    from pathlib import Path
    from types import SimpleNamespace
    from urllib.request import Request,urlopen
    service=notebook.get('_ohayo_service')
    originals=notebook.get('_ohayo_dual_providers')
    if not service or not originals or len(originals)!=2 or any(p._runtime is None for p in originals):
        raise RuntimeError('Chay khoi dong Noob T4 x2 truoc; sau do chi chay cell completion moi nay.')
    if service.get('completion_signature')==signature and service['thread_alive']():
        return notebook['_ohayo_completion_state']
    old_server=service['server']
    if not hasattr(old_server,'busy_count') or old_server.busy_count():
        raise RuntimeError('Dang co yeu cau AI. Doi hoan tat roi chay lai cell; khong restart.')
    token=os.environ.get('OHAYO_INFERENCE_TOKEN')
    if not token:
        from kaggle_secrets import UserSecretsClient
        token=UserSecretsClient().get_secret('OHAYO_INFERENCE_TOKEN')
    public=completion_public_config(service,token)
    # Drain legacy admissions before any adapter toggle: its locks are not our new locks.
    pause_completion_service(service)
    alias='ohayo_completion_'+signature[:12]
    adapters,_=load_profile_bundle(bundle,Path('/kaggle/working')/alias,alias,include_rag=False)
    base=importlib.import_module(alias+'.ai.providers.base')
    local=importlib.import_module(alias+'.ai.providers.local')
    from peft.tuners.lora import LoraLayer
    replicas=[];audits=[];model_ids=[]
    for original in originals:
        audit=original.serving_identity()
        if (audit['arm']!='tuned_rag' or audit['adapter_sha256']!=notebook['EXPECTED_ADAPTER_SHA256']
                or not audit['tensor_values_match'] or audit['trainable_parameters']!=0):
            raise RuntimeError('Noob adapter identity is not verified')
        config=base.ModelConfig(**asdict(original.config))
        model,tokenizer,torch=original._runtime
        if model.training or any(p.requires_grad for p in model.parameters()):
            raise RuntimeError('Inference requires frozen weights and eval mode')
        adapters.validate_adapter(original.adapter_path,original.adapter_sha256,config)
        adapters.check_active_adapter(model)
        local.LocalModelProvider(config)._check_runtime(model,tokenizer,torch,check_identity=False)
        views={}
        for profile,cls in [('base_rag',adapters.TrainingTokenizerProvider),('tuned_rag',adapters.AdapterModelProvider)]:
            view=cls(config,adapter_path=original.adapter_path,adapter_sha256=original.adapter_sha256)
            view._runtime=original._runtime;view._borrowed_runtime=True
            view.training_tokenizer_sha256=original.training_tokenizer_sha256
            view.tokenizer_audit=original.tokenizer_audit
            if profile=='tuned_rag':view.adapter_audit=dict(audit)
            views[profile]=SimpleNamespace(provider=view)
        layers=[layer for layer in model.modules() if isinstance(layer,LoraLayer)]
        def validate(profile,model=model,layers=layers):
            if profile=='tuned_rag':adapters.check_active_adapter(model)
            elif not layers or any(not layer.disable_adapters or layer.merged_adapters for layer in layers):
                raise RuntimeError('Base still has an active/merged adapter')
        replica=ProfileReplica(views,model.disable_adapter,validate)
        with replica.using('base_rag'):pass
        with replica.using('tuned_rag'):pass
        model_ids.append(id(model));replicas.append(replica);audits.append(dict(audit))
    if model_ids!=[id(r.pipelines['base_rag'].provider._runtime[0]) for r in replicas]:
        raise RuntimeError('GPU model objects changed')
    namespace={}
    code=gateway_source.replace('apps.ai',alias+'.ai')
    exec(compile(code,'ohayo-completion-gateway','exec'),namespace)
    def identity():
        return dict(arm='switchable_rag',default_profile='tuned_rag',model_profiles=list(PROFILES),
             replicas=[dict(audit,arm='switchable_rag',**r.snapshot()) for r,audit in zip(replicas,audits)],
             extension_sha256=signature,model_objects_preserved=True,
             base_equivalence='ADAPTER_DISABLED_NOT_INDEPENDENT_RELOAD_TEST')
    try:
        server=namespace['start_completion_gateway'](replicas,token,public,identity_provider=identity,handler_wrapper=profile_handler)
    except Exception:
        legacy={};exec(notebook['OHAYO_GATEWAY_SOURCE'],legacy)
        from apps.ai.rag import RAGPipeline,GenerationConfig
        pipelines=[RAGPipeline(p,GenerationConfig(model=p.config,prompt_version=public.get('prompt_version','bounded_guidance'))) for p in originals]
        restored=legacy['start_gateway'](pipelines,token,public,identity_provider=notebook.get('_ohayo_serving_identity'))
        service.update(server=restored,thread_alive=restored.service_thread.is_alive,paused=False)
        raise
    service.update(server=server,thread_alive=server.service_thread.is_alive,completion_signature=signature,paused=False)
    state=dict(service=service,replicas=replicas,token=token,config=namespace['compute_config'](public),signature=signature)
    notebook['_ohayo_completion_state']=state
    return state


def smoke_completion_service(state):
    import hashlib,json
    from datetime import datetime,timezone
    from pathlib import Path
    from urllib.request import Request,urlopen
    from urllib.error import HTTPError
    report=dict(status='COMPLETION_GPU_SMOKE_FAILED',extension_sha256=state['signature'],
                scope='Raw compute transport smoke; RAG/citation/memory/summary acceptance must run from BE',cases=[])
    # Test content only; production system prompts are supplied by the backend.
    messages=[dict(role='user',content='Chỉ trả lời một từ tiếng Việt: sẵn sàng.')]
    digest=hashlib.sha256(json.dumps(messages,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    for profile in PROFILES:
        for action in ('count_tokens','generate'):
            print('COMPLETION_GPU_TEST:',profile,action,flush=True)
            payload=dict(protocol='completion_v1',action=action,model_profile=profile,messages=messages,
                         prompt_sha256=digest,config=state['config'],options={'max_new_tokens':64} if action=='generate' else {})
            request=Request('http://127.0.0.1:8765/completion',data=json.dumps(payload,ensure_ascii=False).encode(),
                headers={'Authorization':'Bearer '+state['token'],'Content-Type':'application/json','X-OHAYO-Model-Profile':profile})
            try:
                with urlopen(request,timeout=100) as response:
                    result=json.load(response);status=response.status
                    acknowledged=response.headers.get('X-OHAYO-Model-Profile')
                passed=(status==200 and acknowledged==profile and result.get('receipt',{}).get('prompt_sha256')==digest
                        and result['receipt']['model_profile']==profile)
                passed=passed and ((type(result.get('count')) is int and result['count']>0) if action=='count_tokens'
                        else result.get('output',{}).get('finish_reason')=='eos' and bool(result['output'].get('text','').strip()))
            except HTTPError as error:
                status=error.code;result=json.loads(error.read(16384));passed=False
            except Exception as error:
                status=None;result=dict(error_type=type(error).__name__);passed=False
            report['cases'].append(dict(profile=profile,action=action,http=status,passed=bool(passed),result=result))
            print('COMPLETION_GPU_RESULT:',profile,action,'PASS' if passed else 'FAIL','HTTP',status,flush=True)
    for replica in state['replicas']:replica.snapshot()
    if all(row['passed'] for row in report['cases']):report['status']='COMPLETION_GPU_SMOKE_PASSED'
    target=Path('/kaggle/working')/('ohayo-completion-smoke-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(report['status'],'| private report:',target,flush=True)
    return report,target
