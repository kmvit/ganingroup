from django.contrib import messages
from django.contrib.auth.models import Group
from django.contrib.auth.views import LoginView
from django.db import transaction
from django.db.models import BooleanField, Case, Count, Value, When
from django.db.models.deletion import ProtectedError
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape, format_html, linebreaks
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_safe, require_http_methods

from .access import MANAGER_GROUP, cabinet_access, manager_accounts
from .extraction import extract_text, legacy_word_text, looks_like_html
from .forms import CabinetLoginForm, CategoryForm, DocumentForm, ManagerForm
from .models import Category, Document
from .word import word_paragraphs


DOCUMENT_STATUS = Case(
    When(assistant_text='', then=Value(False)), default=Value(True), output_field=BooleanField(),
)


class CabinetLoginView(LoginView):
    template_name = 'cabinet/login.html'
    authentication_form = CabinetLoginForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Use the site's branding from its template context processor.
        context.pop('site', None)
        return context


@cabinet_access
@require_safe
def catalog(request):
    categories = Category.objects.annotate(total=Count('document'))
    category_id = request.GET.get('category', '')
    selected = get_object_or_404(categories, pk=int(category_id)) if category_id.isascii() and (
        category_id.isdigit() and len(category_id) <= 18
    ) else None
    query = request.GET.get('q', '').strip()[:200]
    documents = Document.objects.select_related('category').defer('html', 'assistant_text').annotate(
        has_assistant_text=DOCUMENT_STATUS,
    )
    if selected:
        documents = documents.filter(category=selected)
    if query:
        term = query.casefold()
        documents = [item for item in documents if term in item.title.casefold() or term in item.filename.casefold()]
    return render(request, 'cabinet/catalog.html', {
        'categories': categories, 'selected': selected, 'documents': documents, 'query': query,
    })


def _input(request):
    return request.POST if request.method == 'POST' else None


def _form(request, form, title, back, **context):
    return render(request, 'cabinet/form.html', {
        'form': form, 'title': title, 'back': back, **context,
    })


@cabinet_access(moderator=True)
@require_http_methods(['GET', 'POST'])
def add_category(request):
    form = CategoryForm(_input(request))
    if form.is_valid():
        category = form.save()
        messages.success(request, 'Категория создана.')
        return redirect(f"{reverse('cabinet:catalog')}?category={category.pk}")
    return _form(request, form, 'Новая категория', reverse('cabinet:catalog'))


@cabinet_access
@require_safe
def document(request, pk):
    item = get_object_or_404(
        Document.objects.select_related('category').defer('assistant_text').annotate(
            has_assistant_text=DOCUMENT_STATUS,
        ), pk=pk,
    )
    context = {'document': item}
    if item.format == 'docx':
        with _open_file(item) as file:
            context['paragraphs'] = word_paragraphs(file)
    elif item.format == 'doc':
        context['paragraphs'] = legacy_word_text(item.file.path).splitlines()
    return render(request, 'cabinet/document.html', context)


def _open_file(item):
    if not item.file:
        raise Http404
    try:
        return item.file.storage.open(item.file.name, 'rb')
    except FileNotFoundError as error:
        raise Http404 from error


@cabinet_access
@require_safe
@xframe_options_sameorigin
def preview(request, pk):
    item = get_object_or_404(Document.objects.defer('assistant_text'), pk=pk)
    if item.format == 'html':
        body = item.html if looks_like_html(item.html) else linebreaks(escape(item.html))
        response = HttpResponse(
            '<!doctype html><html lang="ru"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<style>body{font:16px/1.6 system-ui;margin:24px;overflow-wrap:anywhere}'
            'table{border-collapse:collapse}th,td{border:1px solid #bbb;padding:4px 8px}</style>'
            f'{body}'
        )
        response['Content-Security-Policy'] = (
            "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
        )
    elif item.format == 'pdf' or item.content_type.startswith('image/'):
        response = FileResponse(_open_file(item), content_type=item.content_type, filename=item.filename)
    else:
        raise Http404
    response['X-Content-Type-Options'] = 'nosniff'
    response['Referrer-Policy'] = 'no-referrer'
    return response


@cabinet_access
@require_safe
def download(request, pk):
    item = get_object_or_404(Document.objects.defer('html', 'assistant_text'), pk=pk)
    response = FileResponse(
        _open_file(item), as_attachment=True, content_type=item.content_type, filename=item.filename,
    )
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@cabinet_access(moderator=True)
@require_http_methods(['GET', 'POST'])
def edit_document(request, pk=None):
    item = get_object_or_404(Document, pk=pk) if pk is not None else Document()
    previous_file = item.file.name
    previous_html = item.html
    previous_update = item.updated_at
    back = reverse('cabinet:document', args=[pk]) if pk is not None else reverse('cabinet:catalog')
    form = DocumentForm(_input(request), request.FILES if request.method == 'POST' else None, instance=item)
    if form.is_valid():
        item = form.save(commit=False)
        upload = form.cleaned_data['file']
        if not item.assistant_allowed:
            item.assistant_text = ''
        elif upload or item.html != previous_html or not item.assistant_text:
            item.assistant_text = extract_text(html=item.html, upload=upload, stored_file=item.file)
        if item.html:
            item.file = ''
            item.filename = ''
        elif upload:
            item.filename = ''.join(char for char in upload.name if char.isprintable()) or 'document'
            item.file.save(upload.name, upload, save=False)
        try:
            if pk is None:
                item.save()
                saved = True
            else:
                saved = Document.objects.filter(pk=pk, updated_at=previous_update).update(
                    category_id=item.category_id, title=item.title, html=item.html, file=item.file.name,
                    filename=item.filename, updated_at=timezone.now(), assistant_allowed=item.assistant_allowed,
                    assistant_text=item.assistant_text,
                )
        except Exception:
            if upload:
                item.file.delete(save=False)
            raise
        if saved:
            if previous_file and previous_file != item.file.name:
                transaction.on_commit(lambda: item.file.storage.delete(previous_file), robust=True)
            messages.success(request, 'Документ сохранён.')
            if item.assistant_allowed and not item.assistant_text:
                messages.warning(request, 'Из документа не удалось извлечь текст для ассистента.')
            return redirect('cabinet:document', pk=item.pk)
        if upload:
            item.file.delete(save=False)
        form.add_error(None, format_html(
            'Документ уже изменился. <a href="{}">Откройте актуальную версию</a>.', request.path,
        ))
    return _form(request, form, 'Редактировать документ' if pk else 'Новый документ', back, multipart=True)


def _confirm_delete(request, item, kind, back):
    return render(request, 'cabinet/delete.html', {'item': item, 'kind': kind, 'back': back})


@cabinet_access(moderator=True)
@require_http_methods(['GET', 'POST'])
def delete_category(request, pk):
    category = get_object_or_404(Category, pk=pk)
    back = f"{reverse('cabinet:catalog')}?category={pk}"
    if request.method == 'POST':
        try:
            category.delete()
        except ProtectedError:
            pass
        else:
            messages.success(request, 'Категория удалена.')
            return redirect('cabinet:catalog')
    elif not category.document_set.exists():
        return _confirm_delete(request, category.name, 'категорию', back)

    messages.error(request, 'Перенесите документы в другую категорию или удалите их, чтобы удалить категорию.')
    return redirect(back)


@cabinet_access(moderator=True)
@require_http_methods(['GET', 'POST'])
def delete_document(request, pk):
    if request.method == 'POST':
        with transaction.atomic():
            item = get_object_or_404(Document.objects.select_for_update(), pk=pk)
            file = item.file
            item.delete()
            if file:
                transaction.on_commit(lambda: file.delete(save=False), robust=True)
        messages.success(request, 'Документ удалён.')
        return redirect('cabinet:catalog')
    item = get_object_or_404(Document, pk=pk)
    return _confirm_delete(request, item.title, 'документ', reverse('cabinet:document', args=[pk]))


@cabinet_access(moderator=True)
@require_safe
def managers(request):
    return render(request, 'cabinet/managers.html', {'managers': manager_accounts().order_by('username')})


@sensitive_post_parameters('password1', 'password2')
@cabinet_access(moderator=True)
@require_http_methods(['GET', 'POST'])
def edit_manager(request, pk=None):
    with transaction.atomic():
        accounts = manager_accounts()
        if request.method == 'POST':
            accounts = accounts.select_for_update()
        account = get_object_or_404(accounts, pk=pk) if pk is not None else None
        form = ManagerForm(_input(request), instance=account)
        if form.is_valid():
            account = form.save(commit=False)
            fields = list(form._meta.fields)
            if form.cleaned_data.get('password1'):
                form.set_password_and_save(account, commit=False)
                fields.append('password')
            if pk is None:
                account.save()
                account.groups.add(Group.objects.get(name=MANAGER_GROUP))
            else:
                account.save(update_fields=fields)
            messages.success(request, 'Учётная запись сохранена.')
            return redirect('cabinet:managers')
    return _form(request, form, 'Редактировать менеджера' if pk else 'Новый менеджер', reverse('cabinet:managers'))


@cabinet_access(moderator=True)
@require_http_methods(['GET', 'POST'])
def delete_manager(request, pk):
    if request.method == 'POST':
        with transaction.atomic():
            get_object_or_404(manager_accounts().select_for_update(), pk=pk).delete()
        messages.success(request, 'Учётная запись удалена.')
        return redirect('cabinet:managers')
    account = get_object_or_404(manager_accounts(), pk=pk)
    return _confirm_delete(request, account.username, 'учётную запись', reverse('cabinet:manager_edit', args=[pk]))
