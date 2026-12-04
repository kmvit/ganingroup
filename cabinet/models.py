from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.utils.deconstruct import deconstructible


FILE_TYPES = {
    'pdf': 'application/pdf',
    'doc': 'application/msword',
    'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'jpg': 'image/jpeg',
    'jpeg': 'image/jpeg',
    'png': 'image/png',
    'webp': 'image/webp',
}


@deconstructible
class EmployeeDocumentStorage(FileSystemStorage):
    @property
    def location(self):
        return str(settings.EMPLOYEE_DOCUMENT_ROOT.resolve())

    def url(self, name):
        raise NotImplementedError('Файлы доступны только через личный кабинет.')


def document_path(instance, filename):
    return f'{uuid4().hex}{Path(filename).suffix.lower()}'


class Category(models.Model):
    name = models.CharField('Название', max_length=120, unique=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Document(models.Model):
    category = models.ForeignKey(Category, verbose_name='Категория', on_delete=models.PROTECT)
    title = models.CharField('Название', max_length=200)
    file = models.FileField(
        'Файл', storage=EmployeeDocumentStorage(
            file_permissions_mode=0o600, directory_permissions_mode=0o700,
        ),
        upload_to=document_path, blank=True,
    )
    filename = models.CharField(max_length=255, blank=True, editable=False)
    html = models.TextField('Текст страницы', blank=True)
    assistant_allowed = models.BooleanField('Разрешить ИИ-ассистенту читать документ', default=False)
    assistant_text = models.TextField(blank=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', '-pk']

    @property
    def format(self):
        return Path(self.file.name).suffix[1:] if self.file else 'html'

    @property
    def content_type(self):
        return FILE_TYPES.get(self.format, 'application/octet-stream')
