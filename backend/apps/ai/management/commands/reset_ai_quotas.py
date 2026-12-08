from uuid import uuid4
from django.core.management.base import BaseCommand
from django.db import transaction
from apps.ai.operations import _lock


class Command(BaseCommand):
    help = 'Start a new shared AI quota epoch when the HTTP backend starts.'

    def handle(self, *args, **options):
        with transaction.atomic():
            gate = _lock()
            gate.quota_epoch = uuid4()
            gate.save(update_fields=['quota_epoch'])
        self.stdout.write('AI usage quotas refreshed for backend startup.')
