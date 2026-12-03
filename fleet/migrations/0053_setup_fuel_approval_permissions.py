from django.db import migrations


def setup_fuel_approval_permissions(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    Permission = apps.get_model('auth', 'Permission')
    ContentType = apps.get_model('contenttypes', 'ContentType')

    try:
        ct = ContentType.objects.get(app_label='fleet', model='fuelapproval')
    except ContentType.DoesNotExist:
        return

    perms = Permission.objects.filter(content_type=ct)
    for name in ['fleet_manager', 'fleet_employee']:
        group, _ = Group.objects.get_or_create(name=name)
        group.permissions.add(*perms)


def reverse_fuel_approval_permissions(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('fleet', '0052_fuelbeneficiarysetting_operation_type_and_more'),
    ]

    operations = [
        migrations.RunPython(setup_fuel_approval_permissions, reverse_code=reverse_fuel_approval_permissions),
    ]
