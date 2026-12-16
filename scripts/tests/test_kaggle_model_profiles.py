import importlib.util
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
import threading
import tempfile
import unittest
from types import SimpleNamespace
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('model_profiles', ROOT/'scripts/kaggle_model_profiles.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ProfileTests(unittest.TestCase):
    def test_inference_flags_are_restored_after_peft_reenables_gradients(self):
        class Parameter:
            def __init__(self):
                self.requires_grad = True
                self.value = object()
            def requires_grad_(self, enabled):
                self.requires_grad = enabled
        class Model:
            def __init__(self):
                self.training = True
                self.weight = Parameter()
                self.disabled = False
            def eval(self):
                self.training = False
            def parameters(self):
                return [self.weight]
            @contextmanager
            def disable_adapter(self):
                self.disabled = True
                try:
                    yield
                finally:
                    self.disabled = False
                    self.weight.requires_grad_(True)
        model = Model()
        original = model.weight.value
        for fail in (False, True):
            try:
                with module.inference_adapter_disabled(model):
                    self.assertFalse(model.training)
                    self.assertFalse(model.weight.requires_grad)
                    self.assertTrue(model.disabled)
                    if fail:
                        raise RuntimeError('simulated generation failure')
            except RuntimeError:
                self.assertTrue(fail)
            self.assertFalse(model.weight.requires_grad)
            self.assertFalse(model.training)
            self.assertFalse(model.disabled)
            self.assertIs(model.weight.value, original)

    def test_profile_update_drains_before_mutating_models_and_can_retry(self):
        events=[]
        server=SimpleNamespace(shutdown=lambda:events.append('shutdown'),
            wait_idle=lambda timeout:False,server_close=lambda:events.append('close'))
        service=dict(server=server,thread_alive=lambda:True,last_public_config={'model':'Qwen'})
        with self.assertRaises(RuntimeError):
            module.pause_profile_service(service)
        self.assertEqual(events,['shutdown','close'])
        self.assertTrue(service['paused'])
        service['thread_alive']=lambda:False
        with patch('urllib.request.urlopen') as network:
            self.assertEqual(module.profile_public_config(service,'private'),{'model':'Qwen'})
            network.assert_not_called()

    def compute_module(self):
        spec=importlib.util.spec_from_file_location('compute_cell',ROOT/'scripts/kaggle_backend_inference_cell.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        return module

    def test_drain_timeout_closes_listener_and_retry_reads_saved_config(self):
        module=self.compute_module()
        events=[]
        server=SimpleNamespace(shutdown=lambda:events.append('shutdown'),wait_idle=lambda timeout:False,
                               server_close=lambda:events.append('close'))
        service=dict(server=server,thread_alive=lambda:True,last_public_config={'model':'Qwen'})
        with self.assertRaises(RuntimeError):module.pause_completion_service(service)
        self.assertEqual(events,['shutdown','close'])
        service['thread_alive']=lambda:False
        with patch('urllib.request.urlopen') as network:
            self.assertEqual(module.completion_public_config(service,'private'),{'model':'Qwen'})
        network.assert_not_called()

    def test_old_admissions_are_stopped_before_new_provider_bundle_is_used(self):
        module=self.compute_module();events=[]
        server=SimpleNamespace(busy_count=lambda:0,shutdown=lambda:events.append('shutdown'),
            wait_idle=lambda timeout:events.append('idle') or True,server_close=lambda:events.append('close'))
        service=dict(server=server,thread_alive=lambda:True)
        originals=[SimpleNamespace(_runtime=(object(),object(),object())) for _ in range(2)]
        notebook=dict(_ohayo_service=service,_ohayo_dual_providers=originals)
        def bundle(*args,**kwargs):
            self.assertEqual(events,['shutdown','idle','close'])
            raise RuntimeError('stop before models')
        import io
        with patch.dict('os.environ',{'OHAYO_INFERENCE_TOKEN':'x'*40}), \
                patch('urllib.request.urlopen',return_value=io.BytesIO(b'{"config":{"model":"Qwen"}}')), \
                patch.object(module,'load_profile_bundle',bundle,create=True):
            with self.assertRaisesRegex(RuntimeError,'stop before models'):
                module.install_completion_service(notebook,{},'source','a'*64)

    def test_compute_cell_contains_only_providers_and_preserves_initial_notebook_cells(self):
        import ast
        spec=importlib.util.spec_from_file_location('append_compute',ROOT/'scripts/append_backend_inference.py')
        builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
        code=builder.cell_source()
        tree=ast.parse(code)
        values={node.targets[0].id:ast.literal_eval(node.value) for node in tree.body if isinstance(node,ast.Assign)
                and isinstance(node.targets[0],ast.Name) and node.targets[0].id in ('_completion_bundle','_completion_gateway','_completion_helper')}
        self.assertTrue(all('/providers/' in key or key.endswith('/__init__.py') for key in values['_completion_bundle']['files']))
        self.assertNotIn('Quy tắc xử lý question',code)
        self.assertNotIn('GUARDED_SYSTEM',code)
        before={'cells':[{'id':'old','source':['evidence'],'outputs':[{'text':'untouched'}]},
                         {'id':'ohayo-model-profiles-v1','source':['old extension']}], 'metadata':{}}
        after=builder.extended_notebook(before)
        self.assertEqual(after['cells'][0],before['cells'][0])
        self.assertEqual(len(after['cells']),3)
        self.assertEqual(after['cells'][-1]['id'],builder.CELL_ID)
        self.assertEqual(builder.extended_notebook(after),after)
    def test_summary_proxy_preserves_generation_constraints(self):
        observed=[]
        replica,state=self.replica(lambda state,kwargs:observed.append((state['enabled'],kwargs)))
        token=module.REQUEST_PROFILE.set('base_rag')
        try:
            replica.provider.generate(output_regex='allowed',max_new_tokens=64)
        finally:module.REQUEST_PROFILE.reset(token)
        self.assertEqual(observed,[(False,{'output_regex':'allowed','max_new_tokens':64})])
        self.assertTrue(state['enabled'])

    def test_health_can_verify_a_running_base_without_waiting_for_generation(self):
        entered,release=threading.Event(),threading.Event()
        def wait(state,kwargs):
            entered.set()
            if not release.wait(2):raise RuntimeError('test timeout')
        replica,state=self.replica(wait)
        def base():
            token=module.REQUEST_PROFILE.set('base_rag')
            try:replica.generate_answer()
            finally:module.REQUEST_PROFILE.reset(token)
        with ThreadPoolExecutor(1) as pool:
            future=pool.submit(base)
            self.assertTrue(entered.wait(1))
            self.assertEqual(replica.snapshot()['active_request_profile'],'base_rag')
            release.set();future.result(2)
        self.assertTrue(state['enabled'])

    def test_source_bundle_rejects_tampering_and_isolates_original_modules(self):
        import hashlib,sys
        original=sys.modules.get('apps')
        files={'backend/apps/__init__.py':'', 'backend/apps/ai/__init__.py':'',
               'backend/apps/ai/providers/__init__.py':'','backend/apps/ai/providers/adapters.py':'VALUE=3',
               'backend/apps/ai/rag/__init__.py':'from apps.ai.providers.adapters import VALUE'}
        bundle=dict(files=files,manifest=dict(files={k:hashlib.sha256(v.encode()).hexdigest() for k,v in files.items()}))
        with tempfile.TemporaryDirectory() as tmp:
            adapters,rag=module.load_profile_bundle(bundle,tmp,'profile_unit_fixture')
            self.assertEqual(rag.VALUE,3)
            self.assertIs(sys.modules.get('apps'),original)
            bundle['files']['backend/apps/ai/providers/adapters.py']='VALUE=4'
            with self.assertRaisesRegex(ValueError,'Unsafe or changed'):
                module.load_profile_bundle(bundle,tmp,'profile_unit_fixture')

    def test_appended_notebook_preserves_all_old_cells_and_outputs(self):
        spec=importlib.util.spec_from_file_location('append_profiles', ROOT/'scripts/append_model_profiles.py')
        builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
        before={'cells':[{'id':'old','cell_type':'code','source':['print(1)'],'outputs':[{'text':'old evidence'}]}],
                'metadata':{},'nbformat':4,'nbformat_minor':5}
        updated=builder.extended_notebook(before)
        self.assertEqual(updated['cells'][:-2],before['cells'])
        self.assertEqual(len(before['cells']),1)
        self.assertEqual(updated['cells'][-1]['outputs'],[])
        compile(''.join(updated['cells'][-1]['source']),'appended-cell','exec')
        with self.assertRaisesRegex(ValueError,'already exists'):builder.extended_notebook(updated)

    def replica(self, callback=None):
        state = {'enabled': True, 'calls': []}

        @contextmanager
        def disabled():
            state['enabled'] = False
            try:
                yield
            finally:
                state['enabled'] = True

        def validate(profile):
            self.assertEqual(state['enabled'], profile == 'tuned_rag')

        def generate(**kwargs):
            state['calls'].append(state['enabled'])
            if callback:
                return callback(state, kwargs)
            return state['enabled']

        provider = SimpleNamespace(count_tokens=lambda _: 3, generate=generate)
        pipeline = SimpleNamespace(provider=provider, generate_answer=generate)
        replica = module.ProfileReplica({'base_rag':pipeline, 'tuned_rag':pipeline}, disabled, validate)
        return replica, state

    def test_default_and_explicit_profiles_reach_the_requested_adapter_state(self):
        replica, state = self.replica()
        self.assertTrue(replica.generate_answer())
        token = module.REQUEST_PROFILE.set('base_rag')
        try:
            self.assertFalse(replica.generate_answer())
            self.assertFalse(replica.provider.generate())
        finally:
            module.REQUEST_PROFILE.reset(token)
        self.assertTrue(replica.generate_answer())
        self.assertTrue(state['enabled'])

    def test_exception_restores_adapter_before_next_request(self):
        def fail(state, kwargs):
            raise RuntimeError('generation failed')
        replica, state = self.replica(fail)
        token = module.REQUEST_PROFILE.set('base_rag')
        try:
            with self.assertRaises(RuntimeError):
                replica.generate_answer()
        finally:
            module.REQUEST_PROFILE.reset(token)
        self.assertTrue(state['enabled'])
        self.assertIsNone(replica.active_profile)

    def test_two_profiles_cannot_overlap_on_one_gpu(self):
        entered, release = threading.Event(), threading.Event()
        def wait(state, kwargs):
            if not state['enabled']:
                entered.set()
                if not release.wait(2): raise RuntimeError('test timeout')
            return state['enabled']
        replica, state = self.replica(wait)
        def base():
            token = module.REQUEST_PROFILE.set('base_rag')
            try:return replica.generate_answer()
            finally:module.REQUEST_PROFILE.reset(token)
        with ThreadPoolExecutor(2) as pool:
            first = pool.submit(base)
            self.assertTrue(entered.wait(1))
            second = pool.submit(replica.generate_answer)
            self.assertEqual(state['calls'], [False])
            release.set()
            self.assertFalse(first.result(2))
            self.assertTrue(second.result(2))
        self.assertEqual(state['calls'], [False, True])

    def test_different_gpus_can_run_at_the_same_time(self):
        barrier = threading.Barrier(2)
        def wait(state, kwargs):
            barrier.wait(2)
            return state['enabled']
        first,_ = self.replica(wait)
        second,_ = self.replica(wait)
        with ThreadPoolExecutor(2) as pool:
            a=pool.submit(first.generate_answer)
            b=pool.submit(second.generate_answer)
            self.assertTrue(a.result(3)); self.assertTrue(b.result(3))

    def test_invalid_profile_stops_before_generation(self):
        replica,state=self.replica()
        token=module.REQUEST_PROFILE.set('unknown')
        try:
            with self.assertRaises(ValueError):replica.generate_answer()
        finally:module.REQUEST_PROFILE.reset(token)
        self.assertEqual(state['calls'],[])

    def test_authenticated_http_routes_and_acknowledges_profile_without_changing_body(self):
        spec=importlib.util.spec_from_file_location('profile_gateway', ROOT/'backend/apps/ai/inference_gateway.py')
        gateway=importlib.util.module_from_spec(spec);spec.loader.exec_module(gateway)
        def result(state,kwargs):
            answer=str(state['enabled'])
            return SimpleNamespace(to_dict=lambda:{'status':'ANSWERED','answer':answer,'references':[],'usage':None},
                trace=SimpleNamespace(used_source_ids=()))
        replica,state=self.replica(result)
        server=gateway.start_gateway(replica,'x'*40,{'model':'Qwen'},port=0,
            handler_wrapper=module.profile_handler)
        try:
            for profile,expected in [('base_rag','False'),('tuned_rag','True')]:
                request=Request(f'http://127.0.0.1:{server.server_port}/generate',
                    data=json.dumps(dict(question='Q',mode='qa',contexts=[],exercise=None,config={'model':'Qwen'})).encode(),
                    headers={'Authorization':'Bearer '+'x'*40,'X-OHAYO-Model-Profile':profile})
                with urlopen(request,timeout=2) as response:
                    body=json.load(response)
                    self.assertEqual(body['output']['answer'],expected)
                    self.assertEqual(response.headers['X-OHAYO-Model-Profile'],profile)
                    self.assertEqual(set(body),{'output','used_source_ids'})
            request.add_header('X-OHAYO-Model-Profile','unknown')
            with self.assertRaises(HTTPError) as caught:urlopen(request,timeout=2)
            self.assertEqual(caught.exception.code,400)
            request.add_header('Authorization','Bearer wrong')
            with self.assertRaises(HTTPError) as caught:urlopen(request,timeout=2)
            self.assertEqual(caught.exception.code,401)
            self.assertTrue(state['enabled'])
        finally:
            server.shutdown();server.server_close()


if __name__ == '__main__':
    unittest.main()
