from pathlib import Path

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, SetPasswordMixin
from django.core.exceptions import ValidationError
from PIL import Image

from .access import cabinet_role
from .models import Category, Document, FILE_TYPES
from .word import is_docx


class CabinetLoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].label = 'Логин'

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if cabinet_role(user) is None:
            raise self.get_invalid_login_error()


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name']


class DocumentForm(forms.ModelForm):
    file = forms.FileField(
        label='Файл',
        required=False,
        widget=forms.FileInput(attrs={'accept': ','.join(f'.{ext}' for ext in FILE_TYPES)}),
        help_text='PDF, DOC, DOCX, JPG, PNG или WebP. Максимум 10 МБ.',
    )
    html = forms.CharField(
        label='Текст страницы',
        required=False,
        max_length=200_000,
        widget=forms.Textarea(attrs={'rows': 9}),
        help_text='Можно ввести обычный текст или HTML с заголовками, списками и таблицами.',
    )

    class Meta:
        model = Document
        fields = ['category', 'title', 'file', 'html', 'assistant_allowed']
        help_texts = {
            'assistant_allowed': 'Ассистент может использовать сведения из документа в ответах любому '
                                 'посетителю сайта. Фрагменты текста передаются в шлюз модели.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.current_filename = self.instance.filename
        if self.current_filename:
            self.fields['file'].help_text += ' Оставьте поле пустым, чтобы сохранить текущий файл.'
            self.fields['html'].help_text += ' Если заполнить это поле, страница заменит текущий файл.'

    def clean_file(self):
        file = self.files.get(self.add_prefix('file'))
        if not file:
            return file
        if file.size > 10 * 1024 * 1024:
            raise ValidationError('Размер файла превышает 10 МБ.')
        extension = Path(file.name).suffix.lower()[1:]
        if extension not in FILE_TYPES:
            raise ValidationError('Выберите файл поддерживаемого формата.')
        try:
            if extension == 'pdf':
                valid = file.read(5) == b'%PDF-'
            elif extension == 'doc':
                valid = file.read(8).hex() == 'd0cf11e0a1b11ae1'
            elif extension == 'docx':
                valid = is_docx(file)
            else:
                expected = 'JPEG' if extension in {'jpg', 'jpeg'} else extension.upper()
                with Image.open(file, formats=[expected]) as image:
                    valid = image.width * image.height <= 40_000_000
                    image.verify()
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
            valid = False
        finally:
            file.seek(0)
        if not valid:
            raise ValidationError('Не удалось прочитать файл. Проверьте его формат и содержимое.')
        return file

    def clean(self):
        data = super().clean()
        if 'file' not in data or 'html' not in data:
            return data
        if data['file'] and data['html']:
            raise ValidationError('Выберите файл или заполните текст страницы.')
        if not (data['file'] or data['html'] or self.instance.file):
            raise ValidationError('Загрузите файл или заполните текст страницы.')
        return data


class ManagerForm(SetPasswordMixin, forms.ModelForm):
    password1, password2 = SetPasswordMixin.create_password_fields()

    class Meta:
        model = get_user_model()
        fields = ['username', 'first_name', 'last_name', 'is_active']
        labels = {'username': 'Логин', 'is_active': 'Доступ разрешён'}
        help_texts = {'is_active': 'Снимите отметку, чтобы закрыть доступ к кабинету.'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            for name in ('password1', 'password2'):
                self.fields[name].required = False
            self.fields['password1'].help_text = 'Оставьте оба поля пустыми, чтобы сохранить пароль.'

    def clean(self):
        data = super().clean()
        self.validate_passwords()
        if data.get('password1') and not data.get('password2') and not self.has_error('password2'):
            self.add_error('password2', 'Подтвердите новый пароль.')
        if data.get('password2') and not data.get('password1') and not self.has_error('password1'):
            self.add_error('password1', 'Введите новый пароль.')
        return data

    def _post_clean(self):
        super()._post_clean()
        self.validate_password_for_user(self.instance)
