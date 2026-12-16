import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('ai', '0011_chatturn_mode'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.AddField(model_name='generationgate', name='quota_epoch', field=models.UUIDField(default=uuid.uuid4, editable=False)),
        migrations.CreateModel(name='AIUsageWindow', fields=[
            ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, primary_key=True, serialize=False, to=settings.AUTH_USER_MODEL)),
            ('epoch', models.UUIDField()),
            ('started_at', models.DateTimeField(blank=True, null=True)),
            ('used', models.PositiveIntegerField(default=0)),
        ]),
    ]
