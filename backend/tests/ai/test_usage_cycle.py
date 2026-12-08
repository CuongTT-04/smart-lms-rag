from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from apps.users.models import User
from apps.ai.models import GenerationEvent, GenerationGate, AIUsagePolicy
from apps.ai.operations import admit, personal_usage
from apps.documents.exceptions import DocumentError


class UsageCycleTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('cycle-student', role='STUDENT')
        AIUsagePolicy.objects.create(hourly_student=2, hourly_teacher=4)
        self.start = timezone.now()

    def spend(self, at):
        with patch('apps.ai.operations.timezone.now', return_value=at):
            event = admit(self.user, 'qa')
            GenerationEvent.objects.filter(pk=event.pk).update(status='COMPLETED')
            return event

    def read(self, at):
        with patch('apps.ai.operations.timezone.now', return_value=at):
            return personal_usage(self.user)

    def test_reading_usage_does_not_start_the_cycle(self):
        state = self.read(self.start)
        self.assertEqual(state['used'], 0)
        self.assertIsNone(state['started_at'])
        self.assertIsNone(state['resets_at'])

    def test_mid_cycle_use_does_not_extend_deadline_and_all_steps_reset_together(self):
        self.spend(self.start)
        self.spend(self.start + timedelta(minutes=30))
        before = self.read(self.start + timedelta(minutes=59, seconds=59))
        self.assertEqual(before['remaining'], 0)
        self.assertEqual(before['resets_at'], self.start + timedelta(hours=1))
        with patch('apps.ai.operations.timezone.now', return_value=self.start + timedelta(minutes=59, seconds=59)):
            with self.assertRaises(DocumentError) as error:
                admit(self.user, 'hint')
            self.assertEqual(error.exception.code, 'AI_QUOTA_EXCEEDED')
        state = self.read(self.start + timedelta(hours=1))
        self.assertEqual(state['used'], 0)
        self.assertEqual(state['remaining'], 2)
        self.assertIsNone(state['resets_at'])
        self.spend(self.start + timedelta(hours=1, minutes=10))
        self.assertEqual(self.read(self.start + timedelta(hours=1,minutes=10))['resets_at'],
                         self.start + timedelta(hours=2,minutes=10))

    def test_backend_epoch_reset_clears_every_users_quota_without_deleting_history(self):
        self.spend(self.start)
        other = User.objects.create_user('cycle-other', role='STUDENT')
        with patch('apps.ai.operations.timezone.now', return_value=self.start):
            event = admit(other, 'hint')
            GenerationEvent.objects.filter(pk=event.pk).update(status='COMPLETED')
        count = GenerationEvent.objects.count()
        call_command('reset_ai_quotas', stdout=StringIO())
        self.assertEqual(self.read(self.start)['remaining'], 2)
        self.assertEqual(personal_usage(other)['remaining'], 2)
        self.assertEqual(GenerationEvent.objects.count(), count)

    def test_restart_of_a_worker_is_not_a_quota_reset(self):
        self.spend(self.start)
        epoch = GenerationGate.objects.get(pk=1).quota_epoch
        self.assertEqual(self.read(self.start+timedelta(minutes=20))['used'],1)
        self.assertEqual(GenerationGate.objects.get(pk=1).quota_epoch,epoch)

    def test_rejected_queue_request_does_not_start_a_cycle(self):
        other = User.objects.create_user('queue-owner', role='STUDENT')
        with patch('apps.ai.operations.limits', return_value={'hourly_student':2,'hourly_teacher':4,'concurrent':1,'waiting':0,'queue_seconds':10}):
            admit(other,'qa')
            with self.assertRaises(DocumentError):
                admit(self.user,'qa')
        self.assertIsNone(personal_usage(self.user)['started_at'])
        self.assertEqual(personal_usage(self.user)['used'],0)
