"""Least-privilege permission tests for documents.view_material_report and admin notifications."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from apps.notifications.models import Notification
from tests.documents import test_material_access as material

User = get_user_model()


class MaterialReportPermissionTests(TestCase):
    login = material.MaterialAccessTests.login
    upload = material.MaterialAccessTests.upload
    upload_file = material.MaterialAccessTests.upload_file
    prepare = material.MaterialAccessTests.prepare
    publish = material.MaterialAccessTests.publish

    def setUp(self):
        material.MaterialAccessTests.setUp(self)
        self.api = APIClient()
        call_command('seed_admin_groups')
        self.admin_read_group = Group.objects.get(name='OHAYO Admin Read')
        self.institution_group = Group.objects.get(name='OHAYO Institution Manager')

        self.admin_read = User.objects.create_user(
            username='admin_read_only', email='admin.read@example.com',
            password='Password123!', role=User.Role.ADMIN,
        )
        self.admin_read.groups.add(self.admin_read_group)

        self.institution_admin = User.objects.create_user(
            username='admin_inst', email='admin.inst@example.com',
            password='Password123!', role=User.Role.ADMIN,
        )
        self.institution_admin.groups.add(self.institution_group)

        self.bare_admin = User.objects.create_user(
            username='admin_bare', email='admin.bare@example.com',
            password='Password123!', role=User.Role.ADMIN,
        )

        self.blocked_admin = User.objects.create_user(
            username='admin_blocked', email='admin.blocked@example.com',
            password='Password123!', role=User.Role.ADMIN,
            status=User.Status.BLOCKED, is_active=False,
        )
        self.blocked_admin.groups.add(self.admin_read_group)

    def _submit_report(self):
        self.prepare()
        self.assertEqual(self.publish().status_code, 200)
        self.notes_url = self.base + f'study-notes/?version_id={self.version.pk}'
        self.login('student', 'Student123!')
        payload = {
            'items': [],
            'notes': 'Student private note',
            'scope': self.client.get(self.notes_url).json()['scope'],
            'feedback': {'vote': 'dislike', 'report': {'reason': 'Sai nội dung trang 1', 'opinion': 'Cần đối chiếu lại'}},
        }
        response = self.client.put(self.notes_url, payload, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)

    def test_seed_admin_groups_assigns_view_material_report_only_to_admin_read(self):
        self.assertTrue(self.admin_read.has_perm('documents.view_material_report'))
        self.assertTrue(self.admin.has_perm('documents.view_material_report'))
        self.assertFalse(self.institution_admin.has_perm('documents.view_material_report'))
        self.assertFalse(self.bare_admin.has_perm('documents.view_material_report'))

    def test_material_report_recipients_and_target_enforce_active_admin_permission_and_revocation(self):
        self._submit_report()
        recipient_ids = set(
            Notification.objects.filter(kind='MATERIAL_REPORTED').values_list('recipient_id', flat=True)
        )
        # Course owner teacher, superuser admin, and active OHAYO Admin Read receive it.
        self.assertEqual(recipient_ids, {self.teacher.pk, self.admin.pk, self.admin_read.pk})
        self.assertNotIn(self.institution_admin.pk, recipient_ids)
        self.assertNotIn(self.bare_admin.pk, recipient_ids)
        self.assertNotIn(self.blocked_admin.pk, recipient_ids)

        # Course owner teacher keeps existing access to target.
        teacher_notif = Notification.objects.get(kind='MATERIAL_REPORTED', recipient=self.teacher)
        self.api.force_authenticate(self.teacher)
        teacher_res = self.api.get(f'/api/notifications/{teacher_notif.pk}/target/')
        self.assertEqual(teacher_res.status_code, 200)
        self.assertEqual(teacher_res.json()['target']['document_id'], str(self.document_id))

        # Active OHAYO Admin Read can read target, but cannot open PDF or private student notes.
        admin_notif = Notification.objects.get(kind='MATERIAL_REPORTED', recipient=self.admin_read)
        self.api.force_authenticate(self.admin_read)
        target_ok = self.api.get(f'/api/notifications/{admin_notif.pk}/target/')
        self.assertEqual(target_ok.status_code, 200)
        self.assertEqual(target_ok.json()['target']['report']['reason'], 'Sai nội dung trang 1')
        self.assertEqual(self.api.get(self.base + 'view/').status_code, 404)
        self.assertEqual(self.api.get(self.notes_url).status_code, 404)

        # Superuser can read target.
        super_notif = Notification.objects.get(kind='MATERIAL_REPORTED', recipient=self.admin)
        self.api.force_authenticate(self.admin)
        self.assertEqual(self.api.get(f'/api/notifications/{super_notif.pk}/target/').status_code, 200)

        # Revoking permission immediately blocks reading previously received notification.
        self.admin_read.groups.remove(self.admin_read_group)
        self.api.force_authenticate(self.admin_read)
        self.assertEqual(self.api.get(f'/api/notifications/{admin_notif.pk}/target/').status_code, 404)

        # Even if a bare admin or institution manager holds a pre-existing admin report notification, target is denied.
        legacy_bare = Notification.objects.create(
            event_id='legacy-bare-report', recipient=self.bare_admin, kind='MATERIAL_REPORTED',
            title='Có báo cáo', body='Lý do', context=admin_notif.context,
        )
        self.api.force_authenticate(self.bare_admin)
        self.assertEqual(self.api.get(f'/api/notifications/{legacy_bare.pk}/target/').status_code, 404)

        legacy_inst = Notification.objects.create(
            event_id='legacy-inst-report', recipient=self.institution_admin, kind='MATERIAL_REPORTED',
            title='Có báo cáo', body='Lý do', context=admin_notif.context,
        )
        self.api.force_authenticate(self.institution_admin)
        self.assertEqual(self.api.get(f'/api/notifications/{legacy_inst.pk}/target/').status_code, 404)

        # Locking an admin who had permission blocks reading previously received notification.
        self.admin_read.groups.add(self.admin_read_group)
        User.objects.filter(pk=self.admin_read.pk).update(status=User.Status.BLOCKED, is_active=False)
        self.api.force_authenticate(self.admin_read)
        self.assertEqual(self.api.get(f'/api/notifications/{admin_notif.pk}/target/').status_code, 404)

    def test_user_registered_notification_enforces_users_view_user(self):
        new_student = User.objects.create_user(
            username='newly_joined_student', email='joined@example.com',
            password='Password123!', role=User.Role.STUDENT,
        )
        recipient_ids = set(
            Notification.objects.filter(kind='USER_REGISTERED', body=new_student.username).values_list('recipient_id', flat=True)
        )
        self.assertIn(self.admin.pk, recipient_ids)
        self.assertIn(self.admin_read.pk, recipient_ids)
        self.assertNotIn(self.institution_admin.pk, recipient_ids)
        self.assertNotIn(self.bare_admin.pk, recipient_ids)
        self.assertNotIn(self.blocked_admin.pk, recipient_ids)

        legacy = Notification.objects.create(
            event_id='legacy-inst-user', recipient=self.institution_admin, kind='USER_REGISTERED',
            title='Có tài khoản mới', body=new_student.username,
            context={'admin': True, 'user_id': str(new_student.pk)},
        )
        self.api.force_authenticate(self.institution_admin)
        self.assertEqual(self.api.get(f'/api/notifications/{legacy.pk}/target/').status_code, 404)
