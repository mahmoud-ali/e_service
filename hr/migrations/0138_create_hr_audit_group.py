from django.db import migrations


def create_hr_audit_group(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Group = apps.get_model("auth", "Group")
    Group.objects.using(db_alias).get_or_create(name="hr_audit")


class Migration(migrations.Migration):

    dependencies = [
        ("auth", "__first__"),
        ("hr", "0137_alter_employeebasic_no3_2lertibat_and_more"),
    ]

    operations = [
        migrations.RunPython(create_hr_audit_group, migrations.RunPython.noop),
    ]
