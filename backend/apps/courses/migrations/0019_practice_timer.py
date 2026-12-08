from django.db import migrations, models
from django.utils import timezone


def initialise_timers(apps, schema_editor):
    Attempt = apps.get_model('courses', 'AssessmentAttempt')
    now = timezone.now()
    for attempt in Attempt.objects.filter(status='DRAFT', assessment__mode='PRACTICE', assessment__kind='QUIZ').select_related('assessment').iterator():
        attempt.remaining_seconds = max(0, min(attempt.assessment.duration_seconds, (attempt.expires_at - now).total_seconds()))
        attempt.expires_at = attempt.assessment.due_at
        attempt.save(update_fields=['remaining_seconds', 'expires_at'])


class Migration(migrations.Migration):
    dependencies = [('courses', '0018_student_study_visit')]
    operations = [
        migrations.AlterField(model_name='assessment', name='duration_seconds', field=models.PositiveIntegerField(default=1800, null=True, blank=True)),
        migrations.AddField(model_name='assessmentattempt', name='remaining_seconds', field=models.FloatField(null=True, blank=True)),
        migrations.AddField(model_name='assessmentattempt', name='timer_updated_at', field=models.DateTimeField(null=True, blank=True)),
        migrations.RunPython(initialise_timers, migrations.RunPython.noop),
    ]
