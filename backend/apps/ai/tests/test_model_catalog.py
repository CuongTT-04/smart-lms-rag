from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from apps.ai.models import AIModel


class ModelCatalogTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.client.force_authenticate(get_user_model().objects.create_user(
            username='catalog-user', password='test-password', role='STUDENT',
        ))

    def tearDown(self):
        cache.clear()

    @patch('apps.ai.model_catalog.gateway_health')
    def test_registry_names_and_per_profile_availability(self, probe):
        probe.return_value = dict(status='READY', model_profiles=['tuned_rag'])
        AIModel.objects.filter(profile='base_rag').update(display_name='Updated base name')
        response = self.client.get('/api/ai/models/')
        self.assertEqual(response.status_code, 200)
        rows = {row['profile']: row for row in response.json()['models']}
        self.assertEqual(rows['base_rag']['name'], 'Updated base name')
        self.assertFalse(rows['base_rag']['available'])
        self.assertTrue(rows['tuned_rag']['available'])
        self.assertIn('no-store', response['Cache-Control'])
        self.client.get('/api/ai/models/')
        self.assertEqual(probe.call_count, 1)
        AIModel.objects.filter(profile='tuned_rag').update(enabled=False)
        self.assertFalse(self.client.get('/api/ai/models/').json()['models'][0]['available'])

    @patch('apps.ai.model_catalog.gateway_health')
    def test_disconnected_or_draining_gateway_keeps_names_but_no_ready_models(self, probe):
        for state in ['UNAVAILABLE', 'DRAINING']:
            cache.clear()
            probe.return_value = dict(status=state, model_profiles=['base_rag', 'tuned_rag'])
            response = self.client.get('/api/ai/models/')
            self.assertEqual(len(response.json()['models']), 2)
            self.assertFalse(any(row['available'] for row in response.json()['models']))

    @patch('apps.ai.model_catalog.gateway_health')
    def test_missing_profile_contract_is_not_reported_as_available(self, probe):
        probe.return_value = dict(status='READY')
        self.assertFalse(any(row['available'] for row in self.client.get('/api/ai/models/').json()['models']))

    @patch('apps.ai.model_catalog.gateway_health')
    def test_anonymous_request_is_rejected_without_probe(self, probe):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get('/api/ai/models/').status_code, 401)
        probe.assert_not_called()

class GatewayProfileHealthTests(TestCase):
    def test_health_only_exposes_profiles_supported_by_completion_gateway(self):
        import json
        from unittest.mock import MagicMock
        from django.test import override_settings
        from apps.ai.operations import gateway_health

        config = dict(model='Qwen', revision='revision', max_input_tokens=4096,
                      max_output_tokens=1024, timeout_seconds=90, temperature=0)
        opener = MagicMock()
        response = opener.open.return_value.__enter__.return_value
        value = dict(ready=True, replicas=2, in_flight=0, config=config,
                     capabilities=['completion_v1', 'model_profiles_v1'],
                     model_profiles=['base_rag', 'tuned_rag', 'unsupported'])
        with override_settings(AI_GENERATION_CONFIG='unused.json',
                               AI_INFERENCE_URL='https://example.test',
                               AI_INFERENCE_TOKEN='x'*40):
            with patch('apps.ai.operations.Path') as path:
                path.return_value.read_text.return_value = json.dumps(config)
                with patch('apps.ai.remote.build_opener', return_value=opener):
                    response.read.return_value = json.dumps(value).encode()
                    self.assertEqual(gateway_health()['model_profiles'], ['base_rag', 'tuned_rag'])
                    value['model_profiles'] = ['base_rag']
                    response.read.return_value = json.dumps(value).encode()
                    self.assertEqual(gateway_health()['model_profiles'], ['base_rag'])
                    value['capabilities'] = ['completion_v1','legacy_generate_v1','model_profiles_v1']
                    value['config']['prompt_version'] = 'efficient_grounded'
                    path.return_value.read_text.return_value = json.dumps(value['config'])
                    response.read.return_value = json.dumps(value).encode()
                    self.assertEqual(gateway_health()['status'], 'READY')
                    value['capabilities'] = []
                    value.pop('model_profiles')
                    value['serving'] = dict(arm='tuned_rag', replicas=[
                        dict(arm='tuned_rag', active_adapter='default',
                             tensor_values_match=True, tokenizer_matches_training=True)
                        for _ in range(2)])
                    response.read.return_value = json.dumps(value).encode()
                    with override_settings(AI_GENERATOR='apps.ai.remote.generate_answer'):
                        self.assertEqual(gateway_health()['model_profiles'], ['tuned_rag'])
                        value['serving']['replicas'][0]['tensor_values_match'] = False
                        response.read.return_value = json.dumps(value).encode()
                        self.assertNotIn('model_profiles', gateway_health())
                        value['serving']['replicas'][0]['tensor_values_match'] = True
                        response.read.return_value = json.dumps(value).encode()
                    with override_settings(AI_GENERATOR='apps.ai.backend_inference.generate_answer'):
                        self.assertNotIn('model_profiles', gateway_health())
                    value['config'] = {}
                    response.read.return_value = json.dumps(value).encode()
                    self.assertNotIn('model_profiles', gateway_health())

