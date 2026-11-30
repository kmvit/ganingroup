# -*- coding: utf-8 -*-
"""Первичное заполнение БД контентом, который сейчас в вёрстке.

Запуск:  python manage.py seed_content
Повторный запуск ничего не ломает: записи ищутся по ключевым полям (get_or_create).
Флаг --reset очищает контентные таблицы перед заливкой (заявки не трогает).
"""
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction

from calc.models import ConcreteGrade, DeliveryZone
from content.assets_seed import ASSET_MAP
from content.cases import case_for
from content.utils import SD2_URLS
from content.models import (CatalogItem, Department, Direction, Document, MapPoint,
                            ObjectPhoto, ObjectStat, ProjectObject, Review, Stat,
                            TeamMember, TimelineEvent, Vacancy)
from core.models import Card, MenuItem, Page, SiteSettings
from pages.nav import MAIN as NAV_MAIN
from pages.seed_cards import CARDS
from pages.seed_cards_links import CARD_LINKS
from pages.seed_pages import PAGES_CONTENT

STATS = [
    ('250', 'тыс', 'м³ бетона и раствора в год', 'проектная мощность'),
    ('25', '', 'собственных автомиксеров', '+ 10 собственных автобетононасосов'),
    ('293', '', 'вида изделий ЖБИ', 'до 3 млн блоков в год'),
    ('60', '+', 'лет на рынке', 'база — КМВ'),
]

DIRECTIONS = [
    ('Бетон', 'Товарный бетон М100–М600 (спецмарки до М1000 под задачу), растворы. '
     'До 250 000 м³ в год. Доставка миксерами, подача насосами.',
     'produkciya_beton', 'big', False),
    ('ЖБИ', '293 вида: ФБС, кольца, плиты, бордюры', 'produkciya_zhbi', '', False),
    ('Асфальт', 'Асфальтобетонные смеси по ГОСТ Р 58406.2-2020', 'produkciya_asfalt', '', False),
    ('Минеральный порошок', 'МП-1 и МП-2 по ГОСТ 32761-2014', 'produkciya_mineralnyy_poroshok', '', False),
    ('Опалубка UPEX', 'Системы собственного производства. Расчёт комплекта, отгрузка в любой регион, шеф-монтаж.',
     '', 'tall', True),
    ('Карьер', 'Щебень, песок природный, отсев', 'produkciya_inertnye', '', False),
    ('Транспорт', '25 миксеров · 10 собственных автобетононасосов · самосвалы', 'logistika', '', False),
    ('Цемент', 'Фасованный — для мелкого опта', 'produkciya_cement', '', False),
    ('Лаборатория', 'Паспорт качества на каждую партию', 'laboratoriya', '', False),
]

OBJECTS = [
    ('Кисловодск ЖК Замковая', 'Кисловодск', 'бетон',
     'Поставка бетона для строительства ЖК «Замковая» в Кисловодске.'),
    ('Кисловодск Стройжилсервис', 'Кисловодск', 'бетон',
     'Поставка бетона для объекта «Стройжилсервис» в Кисловодске.'),
    ('Санаторий Русел', 'Кисловодск', 'опалубка',
     'Опалубка UPEX для санатория «Русел» в Кисловодске.'),
]

DEPARTMENTS = []  # заказчик: на сайте только телефоны отдела продаж из «Общих данных»

TEAM = [
    ('Михаил Ганин', 'собственник группы'),
    ('уточняется', 'операционный директор СД-2'),
    ('Клиновой', 'директор UPEX'),
    ('Дронкин', 'начальник карьера'),
]

# Заказчик: на сайте только кнопка звонка в отдел персонала — список вакансий не публикуем.
VACANCIES = []

TIMELINE = [
    ('1962', 'Основание производства',
     'Запуск производственной площадки на Кавказских Минеральных Водах.'),
    ('2010', 'Модернизация: смесительные узлы Teka',
     'Немецкое смесительное оборудование — рост качества и объёмов товарного бетона.'),
    ('2011', 'Формовочные линии ZENITH',
     'Немецкие линии ЖБИ — до 293 видов изделий.'),
    ('2015', 'Собственный карьер',
     'Открытие карьера между станицами Зольская и Марьинская — своё сырьё.'),
    ('2019', 'Запуск UPEX',
     'Собственное производство опалубочных систем — отгрузки по всей России.'),
    ('2026', 'Объединение под брендом ГАНИН ГРУПП',
     'Все направления — под единым зонтичным брендом. Один партнёр на весь монолит.'),
]

# (название, широта, долгота, left%, top%, своя площадка)
MAP_POINTS = [
    ('завод · Пятигорск', 44.061033, 42.986830, 30, 50, True),
    ('карьер · Зольская', 44.050000, 43.280000, 20, 64, True),
    ('Ставрополь', 45.044500, 41.969000, 12, 30, False),
    ('Невинномысск', 44.630000, 41.945000, 6, 44, False),
    ('Нальчик', 43.480600, 43.607000, 52, 66, False),
    ('Черкесск', 44.226900, 42.046600, 30, 74, False),
]

REVIEW = ('«Для нас важнее всего был <em>ритм поставок</em> на пике сезона. График монолита '
          'мы не сорвали ни разу — поэтому и продолжаем работать вместе».',
          'Николай Алексеевич Галка', 'директор ООО СЗ «Неруд Зольское»')

# Цены из прайса «Бетоны и растворы», за 1 м³ без доставки.
# Класс переведён в марку по стандартному соответствию (В15 ≈ М200 и т.д.).
CONCRETE_GRADES = [
    ('М100', 'В7,5 W4', 5076, ''),
    ('М150', 'В12,5 W4', 5355, ''),
    ('М200', 'В15 W4', 5596, ''),
    ('М250', 'В20 W4', 5736, ''),
    ('М300', 'В22,5 W4', 6015, ''),
    ('М350', 'В25 W4', 6200, ''),
    ('М400', 'В30 W6-8', 7100, 'пластичность П4'),
    ('М450', 'В35 W6-8', 8320, 'высокомарочный'),
    ('М500', 'В40 W6-8', 8785, 'высокомарочный'),
    ('М600', 'В45 W6-8', 10180, 'высокомарочный'),
    ('спецмарка', '', None, 'подбирает технолог по проекту'),
]

# Доставка из прайса: (зона, за рейс до 5 м³, за 1 м³ от 5 м³, маленький миксер за рейс)
DELIVERY_ZONES = [
    ('Пятигорск, Лермонтов, Винсады, Острогорка, Новый', 4751, 850, 5226),
    ('Ессентуки, ст. Ессентукская, Санамер, Садовый, Энергетик', 4751, 850, 5226),
    ('Капельница, Юца', 5362, 972, 5899),
    ('Железноводск, Белый Уголь, Железноводский', 5974, 1095, 6571),
    ('Горный, Бородыновка, Змейка', 5974, 1095, 6571),
    ('Минеральные Воды, ст. Суворовская, ст. Зольская', 6585, 1217, 7243),
    ('Кисловодск, Левокумка', 6585, 1217, 7243),
]

# Каталоги продукции: (раздел, название, бейджи через ·). Фото грузятся в админке.
CATALOG = [
    ('produkciya_beton', 'Бетон М200 (B15)', 'W4 · П3–П4'),
    ('produkciya_beton', 'Бетон М300 (B22,5)', 'W4 · П3–П4'),
    ('produkciya_beton', 'Бетон М350 (B25)', 'W4 · П3–П4'),
    ('produkciya_beton', 'Бетон М400 (B30)', 'W6–8 · П4'),
    ('produkciya_beton', 'Бетон М500 (B40)', 'W6–8 · П4'),
    ('produkciya_beton', 'Бетон М600 (B45)', 'W6–8 · П4'),
    ('produkciya_beton', 'Бетон М350 пониж. проницаемости', 'B25 · W6–8'),
    ('produkciya_beton', 'Мелкозернистый бетон', 'B7,5–B35'),
    ('produkciya_beton', 'Раствор кладочный', 'М50–М200'),
    ('produkciya_beton', 'Раствор на стяжку', 'М100 · М150'),
    ('produkciya_beton', 'Спецбетоны', 'сульфатостойкий · безусадочный'),
    ('produkciya_zhbi', 'Блоки ФБС', '24.4.6 · 12.4.6'),
    ('produkciya_zhbi', 'Кольца колодезные КС', 'КС10 · КС15 · КС20'),
    ('produkciya_zhbi', 'Плиты перекрытия', 'ПК · ПБ'),
    ('produkciya_zhbi', 'Перемычки', 'ПБ · ПП'),
    ('produkciya_zhbi', 'Тротуарная плитка', 'вибропресс'),
    ('produkciya_zhbi', 'Бордюры', 'БР100 · БР300'),
    ('produkciya_zhbi', 'Стеновые блоки', 'до 3 млн шт/год'),
    ('produkciya_zhbi', 'Ступени и лестничные марши', ''),
    ('produkciya_zhbi', 'Водоотводные лотки', ''),
    ('produkciya_zhbi', 'Палисады', 'благоустройство'),
    ('produkciya_asfalt', 'Плотная А8 (мелкозернистая)', 'ГОСТ 9128'),
    ('produkciya_asfalt', 'Плотная А11', 'ГОСТ 9128'),
    ('produkciya_asfalt', 'Плотная А16', 'ГОСТ 9128'),
    ('produkciya_asfalt', 'Плотная А22', 'ГОСТ 9128'),
    ('produkciya_asfalt', 'Плотная А32', 'ГОСТ 9128'),
    ('produkciya_asfalt', 'ЩМА-16', 'ГОСТ 9128'),
    ('produkciya_asfalt', 'ЩМА-22', 'ГОСТ 9128'),
    ('produkciya_inertnye', 'Щебень мытый фр. 5–10', 'М1000'),
    ('produkciya_inertnye', 'Щебень мытый фр. 10–15', 'М1000'),
    ('produkciya_inertnye', 'Щебень мытый фр. 5–20', 'М1000'),
    ('produkciya_inertnye', 'Щебень мытый фр. 15–20', 'М1000'),
    ('produkciya_inertnye', 'Песок природный мытый', 'Мк 2,5–3,0'),
    ('produkciya_inertnye', 'Песок из отсевов дробления', 'Мк 3,0–3,5'),
    ('produkciya_inertnye', 'Песок тонкий', 'Мк 0,7–1,0'),
    ('produkciya_inertnye', 'Щебёночно-песчаная смесь', '0–10'),
    ('produkciya_inertnye', 'Минеральный порошок', 'МП-1 · МП-2'),
]

# Документы берём из единого списка content/docs_seed.py (файлы — в media/docs/)


class Command(BaseCommand):
    help = 'Заливает в базу контент, который сейчас зашит в вёрстку'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true',
                            help='Очистить контентные таблицы перед заливкой')
        parser.add_argument('--if-empty', action='store_true',
                            help='Заливать только в пустую базу (для автостарта на сервере)')

    @transaction.atomic
    def handle(self, *args, **opts):
        # Общие данные и логотипы обновляем всегда: это безопасно —
        # уже загруженные заказчиком файлы не перезаписываются.
        s = SiteSettings.get()
        s.founded_year = 1962
        s.phone_main = '+7 928 821-72-11, +7 928 821-72-02'
        s.phone_dispatch = '+7 928 821-72-13, +7 928 266-96-03'
        s.phone_upex = ''
        s.email_sales = 'nsale@sd2kmv.ru'
        s.email_main = 'nsale@sd2kmv.ru'
        s.address_office = 'Россия, 357522, Ставропольский край, г. Пятигорск, Черкесское шоссе, 2 (промзона)'
        s.address_plant = 'г. Пятигорск, Черкесское шоссе, 2 (промзона «Скачки»)'
        s.address_quarry = 'между станицами Зольская и Марьинская'
        s.work_hours = ('пн–пт 8:00–17:00 · отгрузка готовых изделий — до 16:30 · '
                        'сб 8:00–15:00 · отгрузка готовых изделий — до 14:30 · '
                        'производство работает, пока не выполнит задачи дня')
        s.work_hours_contact = ('пн–пт 8:00–17:00, отгрузка готовых изделий — до 16:30; '
                                'сб 8:00–15:00, отгрузка — до 14:30')
        s.legal_name = 'ЗАО «Стройдеталь-2»'
        s.requisites = 'ИНН 2632015284 · ОГРН 1022601632151'
        s.copyright_note = 'ГАНИН ГРУПП — маркетинговый бренд группы.'
        s.price_valid_from = date(2026, 7, 18)
        s.delivery_radius_km = 200
        if not s.upex_url:
            s.upex_url = 'https://upex.pro'
        s.save()
        # логотипы из вёрстки — в админку, чтобы заказчик их видел и мог заменить
        logos = [
            ('logo_compact', 'logo-compact.svg'),
            ('logo_compact_light', 'logo-compact-dark.svg'),
            ('logo_full', 'logo.svg'),
            ('logo_full_light', 'logo-dark.svg'),
            ('logo_mark', 'logo-mark.svg'),
        ]
        src_dir = Path(settings.BASE_DIR) / 'static' / 'assets'
        loaded = 0
        for field, filename in logos:
            if getattr(s, field):
                continue                     # заказчик уже загрузил свой — не трогаем
            src = src_dir / filename
            if not src.exists():
                continue
            with src.open('rb') as fh:
                getattr(s, field).save(filename, File(fh), save=False)
            loaded += 1
        if loaded:
            s.save()
        self.stdout.write(f'  • общие данные сайта готовы (логотипов загружено: {loaded})')

        if opts['if_empty'] and Page.objects.exists():
            self.stdout.write('Контент уже есть — заливка пропущена.')
            return

        if opts['reset']:
            for model in (Stat, Direction, ProjectObject, Department, TeamMember,
                          Review, Vacancy, Document, TimelineEvent, MapPoint,
                          ConcreteGrade, DeliveryZone, CatalogItem,
                          ObjectStat, ObjectPhoto):
                model.objects.all().delete()
            MenuItem.objects.all().delete()
            Page.objects.all().delete()
            self.stdout.write(self.style.WARNING('Контентные таблицы очищены'))


        # --- меню ---
        for i, (key, label, url_name, children, ftitle) in enumerate(NAV_MAIN, 1):
            top, _ = MenuItem.objects.get_or_create(
                title=label, parent=None,
                defaults=dict(url_name=url_name or '', footer_title=ftitle, order=i * 10))
            for j, (ctitle, curl, cext) in enumerate(children or [], 1):
                MenuItem.objects.get_or_create(
                    title=ctitle, parent=top,
                    defaults=dict(url_name=curl or '', external_url='', order=j * 10))
        self.stdout.write(f'  • пунктов меню: {MenuItem.objects.count()}')

        # --- страницы ---
        for i, row in enumerate(PAGES_CONTENT):
            Page.objects.update_or_create(
                slug=row['slug'],
                defaults=dict(admin_title=row['admin_title'], h1=row['h1'],
                              subtitle=row['subtitle'],
                              seo_title=row.get('seo_title', ''),
                              seo_description=row.get('seo_description', '')),
            )
        self.stdout.write(f'  • страниц: {Page.objects.count()}')

        # --- плитки страниц ---
        pages_by_slug = {p.slug: p for p in Page.objects.all()}
        for slug, section, order, icon, title, text in CARDS:
            page_obj = pages_by_slug.get(slug)
            if not page_obj:
                continue
            Card.objects.get_or_create(
                page=page_obj, section=section, title=title,
                defaults=dict(icon=icon, text=text, order=order))
        for slug, section, order, icon, title, text, url_name, label in CARD_LINKS:
            page_obj = pages_by_slug.get(slug)
            if not page_obj:
                continue
            Card.objects.get_or_create(
                page=page_obj, section=section, title=title,
                defaults=dict(icon=icon, text=text, order=order,
                              url_name=url_name, link_label=label))
        self.stdout.write(f'  • плиток на страницах: {Card.objects.count()}')

        # --- сущности ---
        for i, (v, sup, label, note) in enumerate(STATS, 1):
            Stat.objects.get_or_create(label=label, defaults=dict(
                value=v, sup=sup, note=note, order=i * 10))

        for i, (title, tagline, url_name, size, is_upex) in enumerate(DIRECTIONS, 1):
            asset = ASSET_MAP.get(title)
            Direction.objects.get_or_create(title=title, defaults=dict(
                tagline=tagline, url_name=url_name, size=size, is_upex=is_upex,
                external_url=(s.upex_url if is_upex else SD2_URLS.get(url_name, '')),
                order=i * 10,
                show_in_assets=bool(asset),
                asset_title=(asset[0] if asset else ''),
                asset_text=(asset[1] if asset else '')))

        for i, (title, city, direction, summary) in enumerate(OBJECTS, 1):
            case = case_for(title) or {}
            obj, created = ProjectObject.objects.get_or_create(title=title, defaults=dict(
                city=city, direction=direction, summary=summary,
                is_featured=(i <= 3), order=i * 10,
                **{k: v for k, v in case.items() if k != 'stats'}))
            if created:
                for j, (value, sup, label, note) in enumerate(case.get('stats', []), 1):
                    ObjectStat.objects.create(project=obj, value=value, sup=sup,
                                              label=label, note=note, order=j * 10)

        for i, title in enumerate(DEPARTMENTS, 1):
            Department.objects.get_or_create(title=title, defaults=dict(
                person='Имя Фамилия', order=i * 10))

        for i, (name, position) in enumerate(TEAM, 1):
            TeamMember.objects.get_or_create(position=position, defaults=dict(
                name=name, order=i * 10))

        text, author, role = REVIEW
        Review.objects.get_or_create(author_role=role, defaults=dict(
            text=text, author=author, is_featured=True, order=10))

        for i, (title, kind, summary) in enumerate(VACANCIES, 1):
            Vacancy.objects.get_or_create(title=title, defaults=dict(
                kind=kind, summary=summary, order=i * 10))

        counters = {}
        for section, title, chips in CATALOG:
            counters[section] = counters.get(section, 0) + 10
            CatalogItem.objects.get_or_create(section=section, title=title, defaults=dict(
                chips=chips, order=counters[section]))

        # документы (сертификаты/декларации) заводятся отдельной командой
        # seed_documents — она проверяет наличие файлов в media/docs/

        for i, (title, gclass, price, note) in enumerate(CONCRETE_GRADES, 1):
            ConcreteGrade.objects.get_or_create(title=title, defaults=dict(
                grade_class=gclass, price=price, note=note,
                is_default=(title == 'М300'), order=i * 10))

        for i, (title, trip, per_m3, small) in enumerate(DELIVERY_ZONES, 1):
            DeliveryZone.objects.get_or_create(title=title, defaults=dict(
                price_trip=trip, price_per_m3=per_m3, price_trip_small=small, order=i * 10))

        for i, (year, title, txt) in enumerate(TIMELINE, 1):
            TimelineEvent.objects.get_or_create(title=title, defaults=dict(
                year=year, text=txt, order=i * 10))

        for i, (title, lat, lng, left, top, is_own) in enumerate(MAP_POINTS, 1):
            MapPoint.objects.get_or_create(title=title, defaults=dict(
                lat=lat, lng=lng, left=left, top=top, is_own=is_own, order=i * 10))

        self.stdout.write(self.style.SUCCESS(
            f'Готово. Цифры: {Stat.objects.count()}, направления: {Direction.objects.count()}, '
            f'объекты: {ProjectObject.objects.count()}, отделы: {Department.objects.count()}, '
            f'команда: {TeamMember.objects.count()}, вакансии: {Vacancy.objects.count()}, '
            f'история: {TimelineEvent.objects.count()}, карта: {MapPoint.objects.count()}, '
            f'документы: {Document.objects.count()}, отзывы: {Review.objects.count()}, '
            f'марки бетона: {ConcreteGrade.objects.count()}, '
            f'зоны доставки: {DeliveryZone.objects.count()}'))
