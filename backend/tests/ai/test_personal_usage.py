from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from apps.users.models import User
from apps.ai.models import AIUsagePolicy, GenerationEvent, AIUsageWindow, GenerationGate
from common.testing import authenticate_client, approved_teacher


class PersonalUsageTests(TestCase):
    def test_own_cycle_usage_matches_admission_and_does_not_consume_quota(self):
        user = User.objects.create_user('usage-student', role='STUDENT')
        other = User.objects.create_user('usage-other', role='STUDENT')
        AIUsagePolicy.objects.create(hourly_student=10, hourly_teacher=30)
        now = timezone.now()
        for status in ['COMPLETED', 'FAILED', 'QUEUED', 'REJECTED']:
            GenerationEvent.objects.create(user=user, mode='qa', status=status, expires_at=now+timedelta(seconds=60))
        old = GenerationEvent.objects.create(user=user, mode='hint', status='COMPLETED', expires_at=now)
        GenerationEvent.objects.filter(pk=old.pk).update(created_at=now-timedelta(hours=2))
        GenerationEvent.objects.create(user=other, mode='qa', status='COMPLETED', expires_at=now)
        gate = GenerationGate.objects.create(pk=1)
        AIUsageWindow.objects.create(user=user, epoch=gate.quota_epoch, started_at=now, used=3)
        count = GenerationEvent.objects.count()
        client = authenticate_client(APIClient(), user)
        response = client.get('/api/ai/usage/')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['used'], 3)
        self.assertEqual(response.json()['remaining'], 7)
        self.assertEqual(response.json()['limit'], 10)
        self.assertIsNotNone(response.json()['next_release_at'])
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        self.assertEqual(GenerationEvent.objects.count(), count)

    def test_requires_authentication(self):
        self.assertEqual(APIClient().get('/api/ai/usage/').status_code, 401)

    def test_teacher_policy_and_zero_floor(self):
        teacher = approved_teacher(User.objects.create_user('usage-teacher', role='TEACHER'))
        AIUsagePolicy.objects.create(hourly_student=10, hourly_teacher=1)
        for _ in range(2):
            GenerationEvent.objects.create(user=teacher, mode='summary', status='COMPLETED', expires_at=timezone.now())
        gate = GenerationGate.objects.create(pk=1)
        AIUsageWindow.objects.create(user=teacher, epoch=gate.quota_epoch, started_at=timezone.now(), used=2)
        response = authenticate_client(APIClient(), teacher).get('/api/ai/usage/')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['limit'], 1)
        self.assertEqual(response.json()['remaining'], 0)
