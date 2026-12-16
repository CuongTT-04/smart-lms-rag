"""Database model names with short-lived, gateway-verified availability."""
import hashlib
from threading import Lock

from django.core.cache import cache
from django.utils import timezone

from .models import AIModel
from .operations import gateway_health
from .runtime import setting

_probe_lock = Lock()


def model_catalog():
    # Only the transport status is cached. Registry edits are read on every call.
    connection = str((setting('AI_INFERENCE_URL'), setting('AI_GENERATION_CONFIG'),
                      setting('AI_GENERATOR')))
    key = 'ai-model-health:' + hashlib.sha256(connection.encode()).hexdigest()
    health = cache.get(key)
    if health is None:
        with _probe_lock:
            health = cache.get(key)
            if health is None:
                health = dict(gateway_health(), checked_at=timezone.now().isoformat())
                cache.set(key, health, timeout=5)
    supported = health.get('model_profiles', [])
    ready = health.get('status') == 'READY'
    return {
        'checked_at': health['checked_at'],
        'refresh_seconds': 10,
        'models': [
            {
                'profile': model.profile,
                'name': model.display_name,
                'available': ready and model.enabled and model.profile in supported,
                'status': 'AVAILABLE' if ready and model.enabled and model.profile in supported else 'UNAVAILABLE',
            }
            for model in AIModel.objects.all()
        ],
    }
