"""Bounded cross-worker admission and content-free operational signals."""
from contextlib import contextmanager
from datetime import timedelta
import json
import math
from pathlib import Path
from time import monotonic, sleep
from urllib.parse import urlsplit
from urllib.request import Request

from django.db import transaction
from django.db.models import Count, Sum, Avg
from django.utils import timezone
from apps.documents.exceptions import DocumentError
from .models import GenerationGate, GenerationEvent, AIUsagePolicy, AIUsageWindow
from .runtime import setting
from .rag.errors import VALIDATION_ERROR_CODES

SAFE_CODES = frozenset({'AI_QUOTA_EXCEEDED', 'AI_QUEUE_FULL', 'AI_QUEUE_TIMEOUT',
    'GENERATION_TIMEOUT', 'GENERATION_UNAVAILABLE', 'GENERATION_BUSY', 'GENERATION_CONFIG_MISMATCH',
    'INVALID_GENERATION', 'OUTPUT_LIMIT_REACHED', 'INCOMPLETE_GENERATION', 'OUT_OF_MEMORY',
    'SUMMARY_GENERATION_FAILED', 'SUMMARY_SOURCE_INCOMPLETE', 'SCOPE_CHANGED', 'NOT_FOUND',
    'AI_NOT_ALLOWED', 'AUTH_REQUIRED', 'TEACHER_NOT_APPROVED', 'INVALID_REQUEST'}) | VALIDATION_ERROR_CODES


def limits():
    values = {}
    policy = AIUsagePolicy.objects.filter(pk=1).values('hourly_student','hourly_teacher').first() or {}
    for key, default, low, high in [('hourly_student', 20, 1, 10000), ('hourly_teacher', 60, 1, 10000), ('concurrent', 1, 1, 2),
                                  ('waiting', 5, 0, 100), ('queue_seconds', 10, 1, 10)]:
        try:
            value = int(policy[key] if key in policy else setting('AI_' + key.upper(), default))
            if not low <= value <= high:
                raise ValueError(key)
            values[key] = value
        except (TypeError, ValueError) as exc:
            raise DocumentError('GENERATION_UNAVAILABLE', 'Cấu hình vận hành AI không hợp lệ.', 503) from exc
    return values


def _lock():
    GenerationGate.objects.get_or_create(pk=1)
    return GenerationGate.objects.select_for_update().get(pk=1)


def _usage_window(user, now, gate):
    # Caller holds the shared gate: concurrent workers cannot spend the same slot.
    window, _ = AIUsageWindow.objects.get_or_create(user=user, defaults={'epoch': gate.quota_epoch})
    if window.epoch != gate.quota_epoch or (window.started_at and now >= window.started_at + timedelta(hours=1)):
        window.epoch = gate.quota_epoch
        window.started_at = None
        window.used = 0
        window.save(update_fields=['epoch', 'started_at', 'used'])
    return window


def _expire(now):
    for status, code in [('QUEUED', 'AI_QUEUE_TIMEOUT'), ('RUNNING', 'GENERATION_TIMEOUT')]:
        GenerationEvent.objects.filter(status=status, expires_at__lte=now).update(
            status='FAILED', code=code, finished_at=now)


def admit(user, mode):
    if mode not in ('qa', 'hint', 'summary', 'general'):
        raise ValueError('Unknown generation mode')
    error = None
    with transaction.atomic():
        gate = _lock()
        policy = limits()
        now = timezone.now()
        _expire(now)
        window = _usage_window(user, now, gate)
        hourly = window.used
        running = GenerationEvent.objects.filter(status='RUNNING').count()
        waiting = GenerationEvent.objects.filter(status='QUEUED').count()
        quota_key = {'STUDENT':'hourly_student','TEACHER':'hourly_teacher'}.get(user.role)
        if quota_key and hourly >= policy[quota_key]:
            error = ('AI_QUOTA_EXCEEDED', 'Bạn đã dùng hết hạn mức AI của chu kỳ hiện tại. Vui lòng chờ làm mới.', 429)
        elif (running >= policy['concurrent'] or waiting > 0) and waiting >= policy['waiting']:
            error = ('AI_QUEUE_FULL', 'Hàng đợi AI đã đầy. Vui lòng thử lại sau.', 429)
        if not error:
            if window.started_at is None:
                window.started_at = now
            window.used += 1
            window.save(update_fields=['started_at', 'used'])
        active = not error and running < policy['concurrent'] and waiting == 0
        event = GenerationEvent.objects.create(user=user, mode=mode,
            status='REJECTED' if error else 'RUNNING' if active else 'QUEUED',
            code=error[0] if error else '', finished_at=now if error else None,
            expires_at=now+timedelta(seconds=150 if active else policy['queue_seconds']))
    if error:
        raise DocumentError(*error)
    return event


def claim(event):
    with transaction.atomic():
        _lock()
        now = timezone.now()
        _expire(now)
        current = GenerationEvent.objects.get(pk=event.pk)
        if current.status == 'FAILED':
            raise DocumentError(current.code, 'Lượt AI đã hết thời gian xử lý. Vui lòng thử lại.',
                                429 if current.code == 'AI_QUEUE_TIMEOUT' else 503)
        if current.status == 'RUNNING':
            return True
        if current.status != 'QUEUED':
            raise DocumentError('GENERATION_UNAVAILABLE', 'Lượt AI không còn hiệu lực.', 503)
        first = GenerationEvent.objects.filter(status='QUEUED').order_by('created_at', 'id').first()
        if first.pk == event.pk and GenerationEvent.objects.filter(status='RUNNING').count() < limits()['concurrent']:
            GenerationEvent.objects.filter(pk=event.pk).update(status='RUNNING', expires_at=now+timedelta(seconds=150))
            return True
    return False


@contextmanager
def generation_slot(user, mode):
    event = admit(user, mode)
    started = monotonic()
    try:
        while not claim(event):
            if monotonic()-started >= limits()['queue_seconds']:
                raise DocumentError('AI_QUEUE_TIMEOUT', 'AI đang bận. Vui lòng thử lại sau.', 429)
            sleep(0.05)

        def call(generate, **arguments):
            if not GenerationEvent.objects.filter(pk=event.pk, status='RUNNING', gateway_calls=0,
                    expires_at__gt=timezone.now()).update(gateway_calls=1):
                raise DocumentError('GENERATION_TIMEOUT', 'Lượt AI đã hết hiệu lực.', 503)
            before = monotonic()
            try:
                output = generate(**arguments)
                usage = output.get('usage') if isinstance(output, dict) else None
                if mode == 'summary' and isinstance(output, dict):
                    usage = {'input_tokens': output.get('input_tokens')}
                tokens = {key: value for key, value in (usage if isinstance(usage, dict) else {}).items()
                          if key in ('input_tokens', 'output_tokens') and type(value) is int and 0 <= value <= 10000000}
                GenerationEvent.objects.filter(pk=event.pk).update(**tokens)
                return output
            finally:
                elapsed = (monotonic()-before)*1000
                if math.isfinite(elapsed):
                    GenerationEvent.objects.filter(pk=event.pk).update(duration_ms=max(0, elapsed))

        call.event = event
        yield call
    except BaseException as exc:
        code = getattr(exc, 'code', '')
        GenerationEvent.objects.filter(pk=event.pk, status__in=['RUNNING', 'QUEUED']).update(
            status='FAILED', code=code if code in SAFE_CODES else 'GENERATION_UNAVAILABLE', finished_at=timezone.now())
        raise
    else:
        GenerationEvent.objects.filter(pk=event.pk, status='RUNNING').update(status='COMPLETED', finished_at=timezone.now())


def gateway_health():
    """No embedding/model load and no private URLs, config or exception text in output."""
    from .remote import NoRedirect, build_opener
    try:
        url = setting('AI_INFERENCE_URL').rstrip('/')
        parsed = urlsplit(url)
        token = setting('AI_INFERENCE_TOKEN')
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
                or parsed.path or parsed.query or parsed.fragment or len(token) < 32):
            raise ValueError('Invalid connection configuration')
        expected = json.loads(Path(setting('AI_GENERATION_CONFIG')).read_text(encoding='utf-8'))
        request = Request(url+'/health', headers={'Authorization':'Bearer '+token, 'ngrok-skip-browser-warning':'1'})
        with build_opener(NoRedirect()).open(request, timeout=3) as response:
            raw = response.read(65537)
        if len(raw) > 65536:
            raise ValueError('Oversized health')
        value = json.loads(raw)
        if 'completion_v1' in value.get('capabilities',[]) and 'legacy_generate_v1' not in value.get('capabilities',[]):
            from .completion_gateway import compute_config
            expected = compute_config(expected)
        if value.get('config') != expected:
            return dict(status='UNAVAILABLE', code='GENERATION_CONFIG_MISMATCH')
        replicas, active = value.get('replicas'), value.get('in_flight')
        if type(value.get('ready')) is not bool or type(replicas) is not int or not 1 <= replicas <= 16 or type(active) is not int or not 0 <= active <= replicas:
            raise ValueError('Invalid health')
        result = dict(status='READY' if value['ready'] else 'DRAINING', replicas=replicas, in_flight=active)
        profiles = value.get('model_profiles')
        capabilities = value.get('capabilities', [])
        if isinstance(profiles, list) and 'model_profiles_v1' in capabilities and ('completion_v1' in capabilities or setting('AI_GENERATOR') == 'apps.ai.remote.generate_answer'):
            result['model_profiles'] = [profile for profile in profiles if profile in ('base_rag', 'tuned_rag')]
        elif setting('AI_GENERATOR') == 'apps.ai.remote.generate_answer':
            # Single-adapter notebooks expose identity rather than switchable profiles.
            serving = value.get('serving', {})
            identities = serving.get('replicas', []) if isinstance(serving, dict) else []
            if (isinstance(serving, dict) and serving.get('arm') == 'tuned_rag'
                    and isinstance(identities, list) and len(identities) == replicas
                    and all(isinstance(item, dict)
                            and item.get('arm') == 'tuned_rag'
                            and item.get('active_adapter') == 'default'
                            and item.get('tensor_values_match') is True
                            and item.get('tokenizer_matches_training') is True
                            for item in identities)):
                result['model_profiles'] = ['tuned_rag']
        return result
    except Exception:
        return dict(status='UNAVAILABLE', code='GENERATION_UNAVAILABLE')


def ai_availability():
    """Return content-free AI readiness state without loading embeddings or models."""
    generator_path = str(setting('AI_GENERATOR') or '').strip()
    config_path = str(setting('AI_GENERATION_CONFIG') or '').strip()
    if not generator_path or not config_path:
        return dict(available=False, status='UNCONFIGURED')
    if generator_path in {'apps.ai.backend_inference.generate_answer', 'apps.ai.remote.generate_answer'} or setting('AI_INFERENCE_URL'):
        health = gateway_health()
        status = health.get('status', 'UNAVAILABLE')
        result = dict(available=(status == 'READY'), status=status)
        if 'code' in health:
            result['code'] = health['code']
        return result
    try:
        from django.utils.module_loading import import_string
        generate = import_string(generator_path)
        config = json.loads(Path(config_path).read_text(encoding='utf-8'))
        ready = callable(generate) and bool(config.get('model')) and bool(config.get('prompt_version'))
    except Exception:
        return dict(available=False, status='UNAVAILABLE', code='GENERATION_UNAVAILABLE')
    return dict(available=ready, status='READY' if ready else 'UNAVAILABLE')


def operations_snapshot():
    now = timezone.now()
    events = GenerationEvent.objects.filter(created_at__gte=now-timedelta(hours=24))
    with transaction.atomic():
        _lock()
        _expire(now)
    return dict(protocol='ayo_operations_v1', as_of=now.isoformat(), window_hours=24, limits=limits(),
        counting='One admitted generation step; polling, replay and no-source answers do not consume quota.',
        queue=dict(running=GenerationEvent.objects.filter(status='RUNNING').count(),
                   waiting=GenerationEvent.objects.filter(status='QUEUED').count()),
        outcomes={row['status']: row['total'] for row in events.values('status').annotate(total=Count('id'))},
        errors={row['code']: row['total'] for row in events.exclude(code='').values('code').annotate(total=Count('id'))},
        generation=events.aggregate(recovered_calls=Count('recovered_at'), gateway_calls=Sum('gateway_calls'), mean_generation_ms=Avg('duration_ms'),
                                    input_tokens=Sum('input_tokens'), output_tokens=Sum('output_tokens')),
        gateway=gateway_health())


def personal_usage(user):
    """A shared fixed hour starts only on the first admitted generation step."""
    with transaction.atomic():
        gate = _lock()
        now = timezone.now()
        policy = limits()
        key = {'STUDENT': 'hourly_student', 'TEACHER': 'hourly_teacher'}.get(user.role)
        limit = policy[key] if key else None
        window = _usage_window(user, now, gate)
        resets_at = window.started_at + timedelta(hours=1) if window.started_at else None
        return {'used': window.used, 'limit': limit,
                'remaining': max(0, limit-window.used) if limit is not None else None,
                'started_at': window.started_at, 'resets_at': resets_at,
                'next_release_at': resets_at, 'window_seconds': 3600,
                'window_type': 'fixed_from_first_use', 'as_of': now}
