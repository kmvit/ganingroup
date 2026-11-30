from django.db import migrations
from django.utils import timezone


OLD_CONTEXT = 'Объект компании «Стройжилсервис» в Кисловодске.'
NEW_CONTEXT = (
    'Поставки бетона для ООО «Стройжилсервис-4» в Кисловодске ведутся '
    'с 17.03.2020 по настоящее время. Основной класс бетона — В25.'
)
NEW_RESULT = (
    'Всего отгружено 34 917,4 м³. Крупные заливки за смену: '
    '1 360 м³ 24.12.2025 и 1 062 м³ 21.08.2026. '
    'Темпы подачи в эти даты — 82,7 и 69,5 м³/ч соответственно.'
)
OLD_TAGLINE = (
    'Товарный бетон М100–М600 (спецмарки до М1000 под задачу), растворы. '
    'До 150 000 м³ в год. Доставка миксерами, подача насосами.'
)


def update_content(apps, schema_editor):
    ProjectObject = apps.get_model('content', 'ProjectObject')
    Stat = apps.get_model('content', 'Stat')
    Direction = apps.get_model('content', 'Direction')

    ProjectObject.objects.filter(
        slug='kislovodsk-stroyzhilservis',
        context=OLD_CONTEXT,
        challenge='', solution='', result='',
    ).update(context=NEW_CONTEXT, result=NEW_RESULT, updated_at=timezone.now())

    Stat.objects.filter(value='150', sup='тыс',
                        label='м³ бетона и раствора в год').update(value='250')
    Direction.objects.filter(
        url_name='produkciya_beton',
        tagline=OLD_TAGLINE,
    ).update(tagline=OLD_TAGLINE.replace('150 000', '250 000'))
    Direction.objects.filter(
        url_name='produkciya_beton',
        asset_text='Смесительные узлы Teka — до 150 000 м³ бетона и раствора в год',
    ).update(asset_text='Смесительные узлы Teka — до 250 000 м³ бетона и раствора в год')


class Migration(migrations.Migration):
    dependencies = [('content', '0023_asphalt_direction_standard')]
    operations = [migrations.RunPython(update_content, migrations.RunPython.noop)]
