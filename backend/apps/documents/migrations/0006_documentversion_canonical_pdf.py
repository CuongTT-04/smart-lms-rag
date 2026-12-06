from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0005_material_report_permission"),
    ]

    operations = [
        migrations.AddField(
            model_name="documentversion",
            name="canonical_pdf_key",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
        migrations.AddField(
            model_name="documentversion",
            name="canonical_pdf_sha256",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
    ]
