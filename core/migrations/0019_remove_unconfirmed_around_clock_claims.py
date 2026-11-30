from django.db import migrations


OLD_SUBTITLE = (
    'Правильный бетон — правильной бригаде — в правильное время. Собственный '
    'автопарк и менеджеры на связи 24/7 в сезон: вам ничего делать не нужно, '
    'мы держим график.'
)
NEW_SUBTITLE = (
    'Правильный бетон — правильной бригаде — в правильное время. Собственный '
    'автопарк и согласованный график поставок: мы держим ритм объекта.'
)
OLD_SEO = (
    'Свой автопарк: 25 миксеров, 10 собственных автобетононасосов, самосвалы. '
    'Менеджеры на связи 24/7, GPS-контроль машин. Подача бетона по графику '
    'по Ставрополью и КМВ.'
)
NEW_SEO = (
    'Свой автопарк: 25 миксеров, 10 собственных автобетононасосов, самосвалы. '
    'GPS-контроль машин. Подача бетона по согласованному графику по Ставрополью и КМВ.'
)


def update_copy(apps, schema_editor):
    alias = schema_editor.connection.alias
    pages = apps.get_model('core', 'Page').objects.using(alias)
    cards = apps.get_model('core', 'Card').objects.using(alias)
    pages.filter(slug='logistika', subtitle=OLD_SUBTITLE).update(subtitle=NEW_SUBTITLE)
    pages.filter(slug='logistika', seo_description=OLD_SEO).update(seo_description=NEW_SEO)
    cards.filter(page__slug='logistika', section='grid1',
                 title='Менеджеры на связи 24/7',
                 text='В сезон отвечаем круглосуточно, знаем статус каждой машины').update(
        title='Менеджер ведёт поставку',
        text='Согласуем график и сообщаем статус каждой машины',
    )
    cards.filter(
        page__slug='uslugi', section='links', title='Логистика',
        text='Собственный автопарк, подача по графику, GPS-контроль машин, '
             'менеджеры на связи 24/7 в сезон',
    ).update(text='Собственный автопарк, подача по согласованному графику, '
                  'GPS-контроль машин')
    cards.filter(
        page__slug='produkciya_kartochka', section='grid1',
        title='Ритм поставок',
        text='Менеджеры на связи 24/7 держат график заливки без простоев',
    ).update(text='Менеджеры согласуют график заливки и контролируют поставки')


class Migration(migrations.Migration):
    dependencies = [('core', '0018_confirm_sitemap_publication_dates')]
    operations = [migrations.RunPython(update_copy, migrations.RunPython.noop)]
