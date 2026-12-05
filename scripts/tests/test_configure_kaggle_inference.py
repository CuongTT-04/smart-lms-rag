import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]


class ConfigureKaggleTests(unittest.TestCase):
    def module(self):
        spec=importlib.util.spec_from_file_location('configure_kaggle',ROOT/'scripts/configure_kaggle_inference.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        return module

    def run_config(self, replicas, memory=False, capabilities=None, serving=None, extra_args=()):
        module=self.module()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            env=root/'.env';env.write_text('AI_INFERENCE_TOKEN='+'x'*40+'\nKEEP_ME=yes\n')
            before=env.read_bytes()
            config=json.loads((ROOT/'backend/config/ai/kaggle-dual-gpu.json').read_text())
            if 'completion_v1' in (capabilities or []):config.pop('prompt_version',None)
            response=io.BytesIO(json.dumps({'ready':True,'replicas':replicas,'config':config,
                'capabilities':capabilities or [], 'serving':serving or {},
                'model_profiles':['base_rag','tuned_rag'] if 'completion_v1' in (capabilities or []) else []}).encode())
            output=io.StringIO()
            with patch.object(module,'ROOT',root), patch.object(module,'build_opener',return_value=SimpleNamespace(open=lambda *a,**kw:response)), \
                    patch('sys.argv',['configure','--url','https://example.test','--dual-gpu','--use-env-token']
                          +(['--chat-memory'] if memory else [])+list(extra_args)),contextlib.redirect_stdout(output):
                status=module.main()
            self.assertNotIn('x'*40,output.getvalue())
            return status,env.read_bytes(),before,(root/'backend/config/ai/kaggle-dual-gpu.json').exists()

    def test_docker_uses_the_verified_dual_profile_file(self):
        status,env,_,exists=self.run_config(2)
        env=env.decode()
        self.assertEqual(status,0)
        self.assertTrue(exists)
        self.assertIn('AI_GENERATION_CONFIG=/app/backend/config/ai/kaggle-dual-gpu.json',env)
        self.assertIn('KEEP_ME=yes',env)

    def test_backend_pipeline_switches_only_after_completion_protocol_is_verified(self):
        args=('--backend-pipeline',)
        status,env,before,exists=self.run_config(2,extra_args=args)
        self.assertEqual(status,1)
        self.assertEqual(env,before)
        self.assertFalse(exists)
        status,env,_,exists=self.run_config(2,capabilities=['completion_v1','model_profiles_v1'],extra_args=args)
        self.assertEqual(status,0)
        self.assertTrue(exists)
        self.assertIn('AI_GENERATOR=apps.ai.backend_inference.generate_answer',env.decode())

    def test_one_replica_does_not_change_env_or_write_dual_config(self):
        status,env,before,exists=self.run_config(1)
        self.assertEqual(status,1)
        self.assertEqual(env,before)
        self.assertFalse(exists)

    def test_memory_requires_capability_before_writing_configuration(self):
        status, env, before, exists = self.run_config(2, memory=True)
        self.assertEqual(status,1)
        self.assertEqual(env,before)
        self.assertFalse(exists)
        status, _, _, exists = self.run_config(2, memory=True, capabilities=['chat_history_v1'])
        self.assertEqual(status,0)
        self.assertTrue(exists)

    def test_pilot_flag_written_only_after_matching_adapter(self):
        adapter_hash = 'a'*64
        args = ('--expected-adapter-sha256', adapter_hash, '--qa-rerank', '1')
        identities = [dict(arm='tuned_rag', device=f'cuda:{i}', adapter_sha256=adapter_hash,
                           active_adapter='default', tensor_values_match=True,
                           tokenizer_matches_training=True) for i in range(2)]
        status, env, before, exists = self.run_config(2, extra_args=args)
        self.assertEqual((status, env, exists), (1, before, False))
        serving = dict(arm='tuned_rag', replicas=identities)
        status, env, _, exists = self.run_config(2, serving=serving, extra_args=args)
        self.assertEqual((status, exists), (0, True))
        self.assertIn(b'AI_QA_RERANK=1', env)
        status, env, before, exists = self.run_config(2, serving=serving, extra_args=(*args, '--check-only'))
        self.assertEqual((status, env, exists), (0, before, False))
