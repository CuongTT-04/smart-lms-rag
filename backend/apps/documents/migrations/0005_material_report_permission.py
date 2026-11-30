from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('documents', '0004_documentstudynotes'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='documentstudynotes',
            options={'permissions': [('view_material_report', 'Can view material reports')]},
        ),
    ]
