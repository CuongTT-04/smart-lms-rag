from django.db import migrations


def check_legacy_policies(apps, schema_editor):
    policy = apps.get_model("courses", "AccessPolicy")
    connection = schema_editor.connection
    if connection.vendor == "postgresql":
        table = schema_editor.quote_name(policy._meta.db_table)
        schema_editor.execute(f"LOCK TABLE {table} IN SHARE ROW EXCLUSIVE MODE")
    if policy.objects.using(connection.alias).exclude(access_type="FREE", price=0).exists():
        raise RuntimeError("Resolve non-free course policies before removing course pricing.")


class Migration(migrations.Migration):
    dependencies = [("courses", "0016_documentcompletion")]

    operations = [
        migrations.RunPython(check_legacy_policies, migrations.RunPython.noop),
        migrations.RemoveConstraint("accesspolicy", "courses_valid_access_price"),
        migrations.RemoveField("accesspolicy", "price"),
        migrations.RemoveField("accesspolicy", "access_type"),
    ]
