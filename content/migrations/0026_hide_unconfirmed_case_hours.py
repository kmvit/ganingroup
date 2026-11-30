from django.db import migrations


def hide_unconfirmed_hours(apps, schema_editor):
    stats = apps.get_model('content', 'ObjectStat').objects.using(
        schema_editor.connection.alias)
    stats.filter(
        project__slug='kislovodsk-zhk-zamkovaya',
        value='24/7', label='круглосуточные поставки',
    ).update(published=False)
    stats.filter(
        project__slug='kislovodsk-stroyzhilservis',
        value='24/7', label='менеджеры на связи',
    ).update(published=False)


class Migration(migrations.Migration):
    dependencies = [('content', '0025_hide_duplicate_object_photos')]
    operations = [migrations.RunPython(hide_unconfirmed_hours, migrations.RunPython.noop)]
