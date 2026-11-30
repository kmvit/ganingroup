from django.db import migrations


def hide_duplicates(apps, schema_editor):
    ObjectPhoto = apps.get_model('content', 'ObjectPhoto')
    photos = ObjectPhoto.objects.using(schema_editor.connection.alias)
    photos.filter(
        project__slug='kislovodsk-zhk-zamkovaya',
        image='objects/gallery/DSC08689_zFdxuoe.JPG',
    ).update(published=False)
    photos.filter(
        project__slug='kislovodsk-stroyzhilservis',
        image='objects/gallery/DSC08691_V4DzxOT.JPG',
    ).update(published=False)


class Migration(migrations.Migration):
    dependencies = [('content', '0024_update_capacity_and_stroyzhilservis_case')]
    operations = [migrations.RunPython(hide_duplicates, migrations.RunPython.noop)]
