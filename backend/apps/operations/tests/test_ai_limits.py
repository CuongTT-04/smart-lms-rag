from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from apps.ai.models import GenerationEvent
from apps.ai.operations import admit, limits
from apps.documents.exceptions import DocumentError
from apps.users.models import User
from common.testing import authenticate_client


class AIUsagePolicyTests(TestCase):
    def setUp(self):
        self.admin=User.objects.create_superuser('quota-admin',password='Private-Test-839!',role='ADMIN')
        self.client=authenticate_client(APIClient(),self.admin)
        self.url='/api/operations/ai-limits/'

    def change(self,student=25,teacher=60,revision=0):
        return self.client.patch(self.url,dict(hourly_student=student,hourly_teacher=teacher,
            expected_revision=revision),format='json')

    def test_edit_persists_audits_and_applies_immediately(self):
        initial=self.client.get(self.url)
        self.assertEqual(initial.status_code,200)
        self.assertEqual(initial.data['revision'],0)
        result=self.change()
        self.assertEqual(result.status_code,200,result.data)
        self.assertEqual(result.data['revision'],1)
        self.assertEqual(limits()['hourly_student'],25)
        log=LogEntry.objects.get()
        self.assertEqual(log.user_id,self.admin.pk)
        self.assertIn('hourly_student',log.change_message)
        self.assertNotIn('password',log.change_message)
        with override_settings(AI_HOURLY_STUDENT=9):
            self.assertEqual(limits()['hourly_student'],25)
        self.assertEqual(self.change(25,60,1).data['revision'],1)
        self.assertEqual(LogEntry.objects.count(),1)

    def test_read_only_admin_cannot_edit_and_permissions_are_live(self):
        reader=User.objects.create_user('quota-read',role='ADMIN')
        reader.user_permissions.add(Permission.objects.get(codename='view_generationevent'))
        self.client=authenticate_client(APIClient(),reader)
        self.assertEqual(self.client.get(self.url).status_code,200)
        self.assertEqual(self.change().status_code,403)
        permission=Permission.objects.get(codename='change_aiusagepolicy')
        reader.user_permissions.add(permission)
        self.assertEqual(self.change().status_code,200)
        reader.user_permissions.remove(permission)
        self.assertEqual(self.change(revision=1).status_code,403)

    def test_other_roles_are_denied(self):
        for role in ['STUDENT','TEACHER']:
            user=User.objects.create_user('quota-'+role,role=role)
            self.client=authenticate_client(APIClient(),user)
            self.assertEqual(self.client.get(self.url).status_code,403)
            self.assertEqual(self.change().status_code,403)

    def test_inactive_admin_cannot_update_policy(self):
        self.admin.status='BLOCKED'
        self.admin.save()
        self.assertIn(self.change().status_code,(401,403))
        self.assertFalse(LogEntry.objects.exists())

    def test_stale_edit_and_invalid_values_do_not_change_limits(self):
        self.assertEqual(self.change().status_code,200)
        self.assertEqual(self.change(30,80,0).status_code,409)
        for value in [0,-1,10001,2.5,True]:
            self.assertEqual(self.change(value,60,1).status_code,400)
        self.assertEqual(self.client.patch(self.url,dict(hourly_student=30,hourly_teacher=60,
            expected_revision=1,concurrent=2),format='json').status_code,400)
        self.assertEqual(limits()['hourly_student'],25)
        self.assertEqual(LogEntry.objects.count(),1)

    def test_both_roles_use_live_policy_and_usage_is_not_reset_by_edit(self):
        self.assertEqual(self.change(1,1).status_code,200)
        for role in ['STUDENT','TEACHER']:
            user=User.objects.create_user('usage-'+role,role=role)
            event=admit(user,'qa')
            GenerationEvent.objects.filter(pk=event.pk).update(status='COMPLETED')
            with self.assertRaises(DocumentError) as caught:
                admit(user,'general')
            self.assertEqual(caught.exception.code,'AI_QUOTA_EXCEEDED')
        self.assertEqual(self.change(2,2,1).status_code,200)
        for user in User.objects.filter(username__startswith='usage-'):
            event=admit(user,'summary')
            GenerationEvent.objects.filter(pk=event.pk).update(status='COMPLETED')
        self.assertEqual(GenerationEvent.objects.filter(status='COMPLETED').count(),4)
