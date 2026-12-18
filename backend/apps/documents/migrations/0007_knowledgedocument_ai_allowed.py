from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('documents', '0006_documentversion_canonical_pdf')]

    operations = [
        migrations.AddField(
            model_name='knowledgedocument',
            name='ai_allowed',
            field=models.BooleanField(default=True),
        ),
    ]
