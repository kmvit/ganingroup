from pathlib import Path

from django.core.files import File
from django.core.files.storage import default_storage
from django.db import migrations


CERTIFICATES = (
    ('sertifikat-plity-dorozhnye.pdf', 'sertifikat-plity-dorozhnye-01456.pdf', 'Действует до 13.09.2029'),
    ('sertifikat-lotki.pdf', 'sertifikat-lotki-vodootvodnye-06295.pdf', 'Действует до 16.06.2027'),
)


def replace_certificates(apps, schema_editor):
    documents = apps.get_model('content', 'Document').objects.using(schema_editor.connection.alias)
    assets = Path(__file__).resolve().parents[1] / 'assets'
    for previous, filename, summary in CERTIFICATES:
        target = f'docs/{filename}'
        if not default_storage.exists(target):
            with (assets / filename).open('rb') as pdf:
                target = default_storage.save(target, File(pdf))
        documents.filter(file__in=(f'docs/{previous}', f'docs/{filename}')).update(
            file=target, summary=summary,
        )


class Migration(migrations.Migration):
    dependencies = [('content', '0027_mineral_powder_asset')]
    operations = [migrations.RunPython(replace_certificates)]
