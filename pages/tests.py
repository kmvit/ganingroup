from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.apps import apps
from importlib import import_module
from types import SimpleNamespace

from django.db import connection

from core.models import Card, MenuItem, Page, SiteSettings
from content.models import Direction, ObjectPhoto, ObjectStat, ProjectObject, Stat


class HomeSearchMetadataTests(TestCase):
    def test_homepage_identifies_site_and_website_schema(self):
        Page.objects.create(
            slug='home', admin_title='Главная',
            seo_title='ГАНИН ГРУПП — официальный сайт производственной группы на КМВ',
            seo_description='ГАНИН ГРУПП — производственная группа на КМВ.',
        )
        response = self.client.get(reverse('home'))
        self.assertContains(response, '<title>ГАНИН ГРУПП — официальный сайт производственной группы на КМВ</title>')
        self.assertContains(response, 'ГАНИН ГРУПП · Кавказские Минеральные Воды')
        self.assertContains(response, '"@type": "WebSite"')
        self.assertContains(response, '"url": "http://testserver/"')

    def test_metadata_migration_preserves_admin_edits(self):
        old_home_title = 'ГАНИН ГРУПП — бетон, ЖБИ и опалубка | завод на КМВ'
        home = Page.objects.create(
            slug='home', admin_title='Главная', seo_title=old_home_title,
            seo_description='Мой текст из админки',
        )
        about = Page.objects.create(
            slug='o_gruppe', admin_title='О группе',
            seo_title='Мой заголовок из админки',
            seo_description='ГАНИН ГРУПП — бренд ЗАО «Стройдеталь-2»: 60+ лет производства на КМВ. Свой карьер, заводы бетона и ЖБИ, лаборатория, автопарк, опалубка UPEX.',
        )
        migration = import_module('core.migrations.0012_homepage_search_metadata')
        migration.update_search_metadata(apps, None)
        home.refresh_from_db()
        about.refresh_from_db()
        self.assertEqual(home.seo_title, migration.NEW['home'][0])
        self.assertEqual(home.seo_description, 'Мой текст из админки')
        self.assertEqual(about.seo_title, 'Мой заголовок из админки')
        self.assertEqual(about.seo_description, migration.NEW['o_gruppe'][1])

    def test_about_heading_migration_preserves_custom_heading(self):
        old_heading = 'О группе <em style="font-style:normal;color:var(--accent)">ГАНИН ГРУПП</em>'
        original = Page.objects.create(slug='o_gruppe', admin_title='О группе', h1=old_heading)
        custom = Page.objects.create(slug='custom_about', admin_title='Другая страница', h1=old_heading)
        migration = import_module('core.migrations.0013_shorten_about_heading')
        migration.shorten_about_heading(apps, None)
        original.refresh_from_db()
        custom.refresh_from_db()
        self.assertEqual(original.h1, 'О группе')
        self.assertEqual(custom.h1, old_heading)
        original.h1 = 'Мой заголовок из админки'
        original.save(update_fields=['h1'])
        migration.shorten_about_heading(apps, None)
        original.refresh_from_db()
        self.assertEqual(original.h1, 'Мой заголовок из админки')


class DeveloperSolutionCardTests(TestCase):
    def test_card_copy_updates_without_overwriting_admin_edits(self):
        page = Page.objects.create(slug='reshenie_zastroyshchikam',
                                   admin_title='Застройщикам ЖК')
        volume = Card.objects.create(
            page=page, section='grid1', title='Объёмы на пике сезона',
            text='Поставка с двух смесительных узлов — пиковая подача до 4000 м³ в сутки')
        pumps = Card.objects.create(
            page=page, section='grid1', title='Насосы на площадке',
            text='8 бетононасосов группы — подача на высоту без субподряда')
        custom = Card.objects.create(
            page=page, section='grid1', title='Насосы на площадке',
            text='Текст, изменённый в админке')

        migration = import_module('core.migrations.0014_update_developer_solution_cards')
        migration.update_developer_solution_cards(apps, None)
        volume.refresh_from_db()
        pumps.refresh_from_db()
        custom.refresh_from_db()
        self.assertEqual(volume.text,
                         'Поставка с 4 смесительных узлов — пиковая подача до 4000 м³ в сутки.')
        self.assertEqual(pumps.text,
                         '10 бетононасосов группы — подача на высоту без субподряда')
        self.assertEqual(custom.text, 'Текст, изменённый в админке')


class RoadSolutionStandardTests(TestCase):
    def test_road_card_and_quote_use_requested_standard(self):
        page = Page.objects.create(slug='reshenie_dorozhnikam', admin_title='Дорожникам')
        card = Card.objects.create(
            page=page, section='grid1', title='Асфальтобетон по ГОСТ',
            text='Смеси по ГОСТ 9128-2009 — песчаные и мелкозернистые',
        )
        migration = import_module('core.migrations.0016_update_road_solution_standard')
        migration.update_road_solution_standard(apps, None)
        card.refresh_from_db()
        self.assertEqual(card.text,
                         'Смеси по ГОСТ Р 58406.2-2020 — песчаные и мелкозернистые')
        response = self.client.get(reverse('reshenie_dorozhnikam'))
        self.assertContains(response, card.text)
        self.assertContains(response, 'Асфальтобетонные смеси по ГОСТ Р 58406.2-2020,')
        self.assertNotContains(response, 'ГОСТ 9128-2009')


class ProductPageTests(TestCase):
    def test_admin_can_create_product_page(self):
        user = get_user_model().objects.create_superuser(
            username='editor', email='editor@example.com', password='test-password')
        self.client.force_login(user)
        add_url = reverse('admin:core_page_add')
        response = self.client.get(add_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Адрес страницы продукции')

        response = self.client.post(add_url, {
            'admin_title': 'Новая продукция',
            'product_slug': 'novaya-produkciya',
            'h1': 'Новая продукция',
            'subtitle': 'Краткое описание',
            'body': 'Подробное описание',
            'video_url': 'https://drive.google.com/file/d/abc123/view',
            'seo_title': '', 'seo_description': '',
            'cards-TOTAL_FORMS': '0', 'cards-INITIAL_FORMS': '0',
            'cards-MIN_NUM_FORMS': '0', 'cards-MAX_NUM_FORMS': '1000',
        })
        self.assertEqual(response.status_code, 302)
        page = Page.objects.get(product_slug='novaya-produkciya')
        self.assertEqual(page.get_absolute_url(), '/produkciya/novaya-produkciya/')

    def test_admin_created_page_can_be_linked_from_product_menu(self):
        page = Page.objects.create(
            slug='custom_produkciya_testovyy_product',
            product_slug='testovyy-product',
            admin_title='Тестовый продукт',
            h1='Тестовый продукт',
            body='Описание продукта',
            video_file='pages/video/test.mp4',
            photo='pages/test.jpg',
        )
        products = MenuItem.objects.create(title='Продукция', url_name='produkciya')
        MenuItem.objects.create(title=page.admin_title, parent=products, page=page)

        response = self.client.get(reverse('product_detail', kwargs={'product_slug': page.product_slug}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Описание продукта')
        self.assertContains(response, '<video class="hero-media hero-media-video" autoplay muted loop playsinline', html=False)
        self.assertContains(response, '/media/pages/video/test.mp4')
        self.assertContains(response, '/media/pages/test.jpg')
        self.assertNotContains(response, '<iframe')
        self.assertContains(response, 'href="/produkciya/testovyy-product/"')
        html = response.content.decode()
        self.assertLess(html.index('<section class="product-hero">'),
                        html.index('aria-label="Хлебные крошки"'))
        self.assertLess(html.index('aria-label="Хлебные крошки"'),
                        html.index('<h1>Тестовый продукт</h1>'))
        self.assertNotIn('<nav class="bc">', html)

    def test_missing_custom_page_returns_404(self):
        response = self.client.get('/produkciya/net-takoy-stranicy/')
        self.assertEqual(response.status_code, 404)


class ObjectCorrectionTests(TestCase):
    def test_repurposed_airport_card_has_kislovodsk_details(self):
        obj = ProjectObject.objects.create(
            title='Кисловодск ЖК Замковая',
            slug='rekonstrukciya-aeroporta-mineralnye-vody',
            city='Минеральные Воды', direction='бетон',
            summary='24 000 м³ бетона (2024) — непрерывные круглосуточные поставки, стратегический объект региона',
            headline='24 000 м³ бетона на реконструкцию аэропорта — круглосуточно',
        )
        ObjectStat.objects.create(project=obj, value='24', label='тыс м³ аэропорту')
        import_module('content.migrations.0018_correct_object_cards').correct_cards(apps, None)

        obj.refresh_from_db()
        self.assertEqual(obj.city, 'Кисловодск')
        self.assertEqual(obj.slug, 'kislovodsk-zhk-zamkovaya')
        self.assertFalse(obj.stats.filter(published=True).exists())
        response = self.client.get(reverse('obekt', args=[obj.slug]))
        self.assertContains(response, 'ЖК «Замковая» в Кисловодске')
        self.assertNotContains(response, 'аэропорта')
        self.assertNotContains(response, 'тыс м³ аэропорту')
        self.assertEqual(self.client.get('/obekty/rekonstrukciya-aeroporta-mineralnye-vody/').status_code, 404)

    def test_segment_button_is_readable_on_light_background(self):
        obj = ProjectObject.objects.create(
            title='Санаторий Русел', slug='sanatoriy-rusel',
            segments='reshenie_promyshlennost',
        )
        response = self.client.get(reverse('reshenie_promyshlennost'))
        self.assertContains(response, 'class="btn btn--line on-light btn--sm"')


class CapacityAndStroyzhilservisTests(TestCase):
    def test_verified_case_and_capacity_are_published(self):
        obj = ProjectObject.objects.create(
            title='Кисловодск Стройжилсервис', slug='kislovodsk-stroyzhilservis',
            context='Объект компании «Стройжилсервис» в Кисловодске.',
            segments='reshenie_zastroyshchikam',
        )
        stat = Stat.objects.create(value='150', sup='тыс',
                                   label='м³ бетона и раствора в год')
        direction = Direction.objects.create(
            title='Бетон', url_name='produkciya_beton',
            tagline='Товарный бетон М100–М600 (спецмарки до М1000 под задачу), растворы. '
                    'До 150 000 м³ в год. Доставка миксерами, подача насосами.',
            asset_text='Смесительные узлы Teka — до 150 000 м³ бетона и раствора в год',
        )
        import_module('content.migrations.0024_update_capacity_and_stroyzhilservis_case').update_content(apps, None)
        obj.refresh_from_db()
        stat.refresh_from_db()
        direction.refresh_from_db()
        self.assertIn('34 917,4 м³', obj.result)
        self.assertIn('82,7 и 69,5 м³/ч', obj.result)
        self.assertEqual(stat.value, '250')
        self.assertIn('250 000 м³', direction.tagline)
        self.assertIn('250 000 м³', direction.asset_text)
        self.assertContains(self.client.get(reverse('obekt', args=[obj.slug])), '34 917,4 м³')
        self.assertContains(self.client.get(reverse('home')), '<div class="v">250<sup>тыс</sup></div>')
        self.assertContains(self.client.get(reverse('o_gruppe')), '<div class="v">250<sup>тыс</sup></div>')


class SiteCorrectionsTests(TestCase):
    def test_unconfirmed_case_hours_are_hidden(self):
        zamkovaya = ProjectObject.objects.create(
            title='Кисловодск ЖК Замковая', slug='kislovodsk-zhk-zamkovaya')
        stroy = ProjectObject.objects.create(
            title='Кисловодск Стройжилсервис', slug='kislovodsk-stroyzhilservis')
        first = ObjectStat.objects.create(
            project=zamkovaya, value='24/7', label='круглосуточные поставки')
        second = ObjectStat.objects.create(
            project=stroy, value='24/7', label='менеджеры на связи')
        import_module('content.migrations.0026_hide_unconfirmed_case_hours').hide_unconfirmed_hours(
            apps, SimpleNamespace(connection=connection))
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertFalse(first.published)
        self.assertFalse(second.published)

    def test_duplicate_gallery_uploads_are_hidden(self):
        zamkovaya = ProjectObject.objects.create(
            title='Кисловодск ЖК Замковая', slug='kislovodsk-zhk-zamkovaya')
        stroy = ProjectObject.objects.create(
            title='Кисловодск Стройжилсервис', slug='kislovodsk-stroyzhilservis')
        original = ObjectPhoto.objects.create(
            project=zamkovaya, image='objects/gallery/DSC08689.JPG')
        duplicate = ObjectPhoto.objects.create(
            project=zamkovaya, image='objects/gallery/DSC08689_zFdxuoe.JPG')
        stroy_duplicate = ObjectPhoto.objects.create(
            project=stroy, image='objects/gallery/DSC08691_V4DzxOT.JPG')
        import_module('content.migrations.0025_hide_duplicate_object_photos').hide_duplicates(
            apps, SimpleNamespace(connection=connection))
        original.refresh_from_db()
        duplicate.refresh_from_db()
        stroy_duplicate.refresh_from_db()
        self.assertTrue(original.published)
        self.assertFalse(duplicate.published)
        self.assertFalse(stroy_duplicate.published)

    def test_logistics_copy_drops_unverified_around_clock_claim(self):
        migration = import_module('core.migrations.0019_remove_unconfirmed_around_clock_claims')
        page = Page.objects.create(
            slug='logistika', admin_title='Логистика',
            subtitle=migration.OLD_SUBTITLE, seo_description=migration.OLD_SEO)
        card = Card.objects.create(
            page=page, section='grid1', title='Менеджеры на связи 24/7',
            text='В сезон отвечаем круглосуточно, знаем статус каждой машины')
        migration.update_copy(apps, SimpleNamespace(connection=connection))
        page.refresh_from_db()
        card.refresh_from_db()
        self.assertEqual(page.subtitle, migration.NEW_SUBTITLE)
        self.assertEqual(page.seo_description, migration.NEW_SEO)
        self.assertEqual(card.title, 'Менеджер ведёт поставку')


class ContactScheduleTests(TestCase):
    def test_confirmed_hours_and_dispatch_numbers_render_separately(self):
        migration = import_module('core.migrations.0020_site_contact_hours')
        site = SiteSettings.get()
        site.phone_main = '+7 928 821-72-11, +7 928 821-72-02'
        site.phone_dispatch = ''
        site.work_hours = migration.OLD_HOURS
        site.work_hours_contact = ''
        site.save()

        migration.update_contacts(apps, SimpleNamespace(connection=connection))
        site.refresh_from_db()
        self.assertEqual(site.work_hours, migration.NEW_HOURS)
        self.assertEqual(site.work_hours_contact, migration.CONTACT_HOURS)
        self.assertEqual(site.phone_dispatch_list, [
            ('+7 928 821-72-13', '+79288217213'),
            ('+7 928 266-96-03', '+79282669603'),
        ])
        contacts = self.client.get(reverse('kontakty'))
        self.assertContains(contacts, 'Диспетчер по бетону')
        self.assertContains(contacts, 'href="tel:+79288217213"')
        self.assertContains(contacts, 'href="tel:+79282669603"')
        self.assertContains(contacts, migration.CONTACT_HOURS)
        self.assertContains(self.client.get(reverse('home')), migration.NEW_HOURS)
