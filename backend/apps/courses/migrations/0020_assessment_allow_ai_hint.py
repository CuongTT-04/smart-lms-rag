from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('courses', '0019_practice_timer')]

    operations = [
        migrations.AddField(
            model_name='assessment',
            name='allow_ai_hint',
            field=models.BooleanField(default=True),
        ),
    ]
