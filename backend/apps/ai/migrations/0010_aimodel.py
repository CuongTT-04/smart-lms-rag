from django.db import migrations, models


def seed_models(apps, schema_editor):
    registry = apps.get_model('ai', 'AIModel')
    for profile, name, order in [
        ('tuned_rag', 'Ayo-Noob-1.0', 0),
        ('base_rag', 'Qwen2.5 7B NF4', 1),
    ]:
        registry.objects.using(schema_editor.connection.alias).get_or_create(
            profile=profile, defaults={'display_name': name, 'sort_order': order},
        )


class Migration(migrations.Migration):
    dependencies = [('ai', '0009_ai_usage_policy')]
    operations = [
        migrations.CreateModel(
            name='AIModel',
            fields=[
                ('profile', models.SlugField(max_length=32, primary_key=True, serialize=False)),
                ('display_name', models.CharField(max_length=100)),
                ('enabled', models.BooleanField(default=True)),
                ('sort_order', models.PositiveSmallIntegerField(default=0)),
            ],
            options={'ordering': ['sort_order', 'profile']},
        ),
        migrations.RunPython(seed_models, migrations.RunPython.noop),
    ]
