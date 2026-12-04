import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from assistant.site_tools import execute_tool

from .access import MANAGER_GROUP, MODERATOR_GROUP
from .models import Category, Document


def docx_upload():
    file = BytesIO()
    with ZipFile(file, 'w') as archive:
        archive.writestr(
            'word/document.xml',
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>Порядок согласования в Word.</w:t></w:r></w:p></w:body>'
            '</w:document>',
        )
    return SimpleUploadedFile('Инструкция.DOCX', file.getvalue())


class CabinetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.moderator = users.create_user(username='moderator')
        cls.moderator.groups.add(Group.objects.get(name=MODERATOR_GROUP))
        cls.manager = users.create_user(username='manager', password='Testrun-Manager-589')
        cls.manager.groups.add(Group.objects.get(name=MANAGER_GROUP))
        cls.other = users.create_user(username='other', password='Testrun-Other-310')
        cls.category = Category.objects.create(name='Инструкции')

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.private = Path(temporary.name)
        settings_override = override_settings(EMPLOYEE_DOCUMENT_ROOT=self.private)
        settings_override.enable()
        self.addCleanup(settings_override.disable)

    def save_document(self, **fields):
        return self.client.post(reverse('cabinet:document_add'), {
            'category': self.category.pk, 'title': 'Регламент командировок', **fields,
        })

    def test_login_and_server_side_access(self):
        home = self.client.get(reverse('home'))
        self.assertContains(home, f'href="{reverse("cabinet:catalog")}"')
        catalog = reverse('cabinet:catalog')
        self.assertRedirects(self.client.get(catalog), f'/cabinet/login/?next={catalog}')
        login = reverse('cabinet:login')
        self.assertContains(self.client.get(login), '/static/assets/logo-compact.svg')
        self.assertEqual(self.client.post(login, {
            'username': 'other', 'password': 'Testrun-Other-310',
        }).status_code, 200)
        self.assertRedirects(self.client.post(login, {
            'username': 'manager', 'password': 'Testrun-Manager-589',
        }), catalog)
        self.assertContains(self.client.get(catalog), 'Документы')
        self.assertEqual(self.save_document(html='<p>Запись</p>').status_code, 403)
        self.assertEqual(self.client.get(reverse('cabinet:managers')).status_code, 403)
        self.assertEqual(self.client.get(reverse('cabinet:logout')).status_code, 405)
        self.assertRedirects(self.client.post(reverse('cabinet:logout')), login)

    def test_file_is_private_and_can_be_replaced_or_removed(self):
        self.client.force_login(self.moderator)
        self.assertEqual(self.save_document(file=docx_upload(), assistant_allowed='on').status_code, 302)
        item = Document.objects.get()
        self.assertEqual(item.format, 'docx')
        self.assertIn('согласования в Word', item.assistant_text)
        original = self.private / item.file.name
        detail = reverse('cabinet:document', args=[item.pk])
        download = reverse('cabinet:download', args=[item.pk])
        # Visitors cannot get the bytes even when they know the document ID.
        self.assertEqual(Client().get(download).status_code, 302)
        self.assertEqual(self.client.get(f'/media/{item.file.name}').status_code, 404)
        self.client.force_login(self.manager)
        self.assertContains(self.client.get(detail), 'Порядок согласования в Word.')
        response = self.client.get(download)
        self.assertIn('attachment', response['Content-Disposition'])
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(b''.join(response.streaming_content), original.read_bytes())
        self.client.force_login(self.moderator)
        edit = reverse('cabinet:document_edit', args=[item.pk])
        self.assertContains(self.client.get(edit), 'Инструкция.DOCX')
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(edit, {'category': self.category.pk, 'title': 'Новый заголовок'})
        self.assertRedirects(response, detail)
        item.refresh_from_db()
        self.assertTrue(original.is_file())
        self.assertFalse(item.assistant_allowed)
        self.assertEqual(item.assistant_text, '')
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(edit, {
                'category': self.category.pk, 'title': item.title, 'html': '<p>Новый текст</p>',
            })
        self.assertRedirects(response, detail)
        self.assertFalse(original.exists())
        self.assertEqual(self.client.get(download).status_code, 404)
        delete = reverse('cabinet:document_delete', args=[item.pk])
        self.assertContains(self.client.get(delete), 'Подтвердить удаление')
        self.client.post(delete)
        self.assertFalse(Document.objects.exists())

    def test_category_filter_html_preview_and_explicit_opt_in(self):
        self.client.force_login(self.moderator)
        response = self.client.post(reverse('cabinet:category_add'), {'name': 'Кадры'})
        self.assertEqual(response.status_code, 302)
        html = '<p>Согласование командировки занимает три дня.</p><script>privateScript()</script>'
        self.assertEqual(self.save_document(html=html).status_code, 302)
        item = Document.objects.get()
        self.assertEqual(item.assistant_text, '')
        self.client.force_login(self.manager)
        filtered = self.client.get(reverse('cabinet:catalog'), {'category': self.category.pk, 'q': 'КОМАНДИРОВОК'})
        self.assertContains(filtered, item.title)
        preview = reverse('cabinet:preview', args=[item.pk])
        response = self.client.get(preview)
        self.assertContains(response, 'занимает три дня')
        self.assertIn("default-src 'none'", response['Content-Security-Policy'])
        self.assertIn('sandbox', response['Content-Security-Policy'])
        self.assertEqual(Client().get(preview).status_code, 302)

    def test_only_moderator_can_confirm_and_delete_empty_category(self):
        delete = reverse('cabinet:category_delete', args=[self.category.pk])
        catalog = reverse('cabinet:catalog')
        selected = f'{catalog}?category={self.category.pk}'
        self.assertEqual(self.client.post(delete).status_code, 302)
        self.client.force_login(self.manager)
        self.assertNotContains(self.client.get(selected), 'Удалить категорию')
        self.assertEqual(self.client.post(delete).status_code, 403)
        self.client.force_login(self.moderator)
        self.assertContains(self.client.get(selected), 'Удалить категорию')
        self.assertContains(self.client.get(delete), 'Удалить категорию «Инструкции»?')
        self.assertTrue(Category.objects.filter(pk=self.category.pk).exists())
        self.assertRedirects(self.client.post(delete), catalog)
        self.assertFalse(Category.objects.filter(pk=self.category.pk).exists())

    def test_category_with_document_is_preserved_if_filled_after_confirmation(self):
        self.client.force_login(self.moderator)
        delete = reverse('cabinet:category_delete', args=[self.category.pk])
        self.assertContains(self.client.get(delete), 'Подтвердить удаление')
        document = Document.objects.create(category=self.category, title='Инструкция', html='Текст')
        response = self.client.post(delete, follow=True)
        self.assertContains(response, 'Перенесите документы в другую категорию')
        document.refresh_from_db()
        self.assertEqual(document.category_id, self.category.pk)

    def test_scan_and_invalid_upload(self):
        self.client.force_login(self.moderator)
        self.assertContains(self.save_document(
            file=SimpleUploadedFile('bad.pdf', b'<h1>HTML</h1>'),
        ), 'Не удалось прочитать файл')
        self.assertFalse(Document.objects.exists())
        image = BytesIO()
        Image.new('RGB', (20, 20), 'white').save(image, format='PNG')
        with patch('cabinet.extraction._ocr', return_value='Текст из тестового скана'):
            self.assertEqual(self.save_document(
                file=SimpleUploadedFile('scan.png', image.getvalue()), assistant_allowed='on',
            ).status_code, 302)
        item = Document.objects.get()
        self.assertIn('тестового скана', item.assistant_text)
        preview = self.client.get(reverse('cabinet:preview', args=[item.pk]))
        self.assertEqual(preview['Content-Type'], 'image/png')
        self.assertEqual(b''.join(preview.streaming_content), image.getvalue())

    def test_moderator_manages_manager_credentials_and_cannot_manage_moderators(self):
        self.client.force_login(self.moderator)
        payload = {
            'username': 'newmanager', 'first_name': 'Анна', 'is_active': 'on',
            'password1': 'Initial-Login-38947', 'password2': 'Initial-Login-38947',
            'is_staff': 'on', 'is_superuser': 'on',
        }
        response = self.client.post(reverse('cabinet:manager_add'), payload)
        self.assertRedirects(response, reverse('cabinet:managers'))
        user = get_user_model().objects.get(username='newmanager')
        self.assertTrue(user.check_password(payload['password1']))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.groups.filter(name=MANAGER_GROUP).exists())
        self.assertEqual(self.client.get(reverse('cabinet:manager_edit', args=[self.moderator.pk])).status_code, 404)
        edit = reverse('cabinet:manager_edit', args=[user.pk])
        self.client.post(edit, {'username': user.username, 'first_name': 'Анна'})
        user.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertTrue(user.check_password(payload['password1']))
        self.client.post(reverse('cabinet:manager_delete', args=[user.pk]))
        self.assertFalse(get_user_model().objects.filter(pk=user.pk).exists())

    @override_settings(ASSISTANT_ENABLED=True, ASSISTANT_DAILY_LIMIT_ENABLED=False)
    def test_public_chat_reads_only_currently_approved_documents(self):
        self.client.force_login(self.moderator)
        self.save_document(assistant_allowed='on', html='<p>Командировки согласует отдел логистики.</p>')
        item = Document.objects.get()
        # Even residual extracted text cannot bypass the flag.
        Document.objects.create(
            category=self.category, title='Секретный регламент командировок',
            assistant_text='Командировки согласует секретный отдел.',
        )
        arguments = {'name': 'search_approved_documents', 'arguments': '{"query":"командировки"}'}
        model_call = {'role': 'assistant', 'tool_calls': [{'id': 'lookup', 'function': arguments}]}
        with patch('assistant.views._model_message', side_effect=[
            model_call, {'content': 'Командировки согласует отдел логистики.'},
        ]) as gateway:
            visitor = Client()
            chat = reverse('assistant_chat')
            response = visitor.post(
                chat, {'message': 'Кто согласует командировки?'}, content_type='application/json',
                HTTP_ORIGIN='https://ganin-group.ru',
            )
            self.assertContains(response, 'отдел логистики')
            self.assertEqual(response.json()['sources'], [])
            results = json.loads(next(
                message['content'] for message in gateway.call_args.args[0] if message['role'] == 'tool'
            ))
            self.assertEqual([entry['title'] for entry in results['entries']], [item.title])
            self.assertEqual(results['entries'][0]['url'], '')
        self.client.post(reverse('cabinet:document_edit', args=[item.pk]), {
            'category': self.category.pk, 'title': item.title, 'html': item.html,
        })
        self.assertEqual(execute_tool('ganin', arguments)[0]['entries'], [])
        self.assertEqual(execute_tool('sd2', arguments)[0]['entries'], [])
        with patch('assistant.views._model_message', return_value=model_call) as gateway:
            visitor.post(chat, {
                'message': 'Кто согласует?', 'session_id': response.json()['session_id'],
            }, content_type='application/json', HTTP_ORIGIN='https://ganin-group.ru')
            context = gateway.call_args_list[0].args[0]
            self.assertFalse(any('отдел логистики' in (message.get('content') or '') for message in context))
