from django.db import migrations, models


OLD_ZHBI_TEXT = 'Формовочные линии ZENITH — 293 вида изделий, до 3 млн блоков в год'
NEW_ZHBI_TEXT = 'Формовочные линии CGM и ZENITH — 293 вида изделий, до 3 млн стеновых блоков в год'
MINERAL_TEXT = ('Минеральный порошок МП-1, МП-2, мука известняковая. '
                'Собственный автопарк для перевозки минерального порошка.')


def update_assets(apps, schema_editor):
    directions = apps.get_model('content', 'Direction').objects.using(schema_editor.connection.alias)
    directions.filter(title='ЖБИ', asset_text=OLD_ZHBI_TEXT).update(asset_text=NEW_ZHBI_TEXT)

    mineral = directions.filter(url_name='produkciya_mineralnyy_poroshok').first()
    if mineral is None:
        return
    updates = {}
    if not mineral.show_in_assets:
        updates['show_in_assets'] = True
    if not mineral.asset_title:
        updates['asset_title'] = 'Производство минерального порошка'
    if not mineral.asset_text:
        updates['asset_text'] = MINERAL_TEXT
    if updates:
        directions.filter(pk=mineral.pk).update(**updates)


class Migration(migrations.Migration):
    dependencies = [('content', '0026_hide_unconfirmed_case_hours')]

    operations = [
        migrations.AlterField(
            model_name='direction',
            name='show_in_assets',
            field=models.BooleanField(default=False,
                                      verbose_name='Показывать в «Производственных активах» (О группе)',
                                      help_text='Плитка появится в блоке активов на «О группе»'),
        ),
        migrations.AddField(
            model_name='direction',
            name='asset_photo',
            field=models.ImageField(blank=True, upload_to='directions/assets/',
                                    verbose_name='Отдельное фото в активах',
                                    help_text='Если пусто — используется фото направления'),
        ),
        migrations.RunPython(update_assets, migrations.RunPython.noop),
    ]
