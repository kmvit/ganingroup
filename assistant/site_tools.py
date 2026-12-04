"""Read-only site data available to the assistant model."""
import json
from datetime import timedelta
from urllib.parse import urlparse

from django.utils import timezone

from cabinet.knowledge import search_approved_documents

from .models import KnowledgePage
from .knowledge import (
    GANIN_PRODUCT_ROUTES, PRODUCT_SECTIONS, delivery_knowledge, document_knowledge, product_knowledge,
    project_knowledge, search_pages, team_knowledge, vacancy_knowledge,
)

MAX_RESULT_CHARS = 16_000


def _function(name, description, properties, required):
    return {
        'type': 'function',
        'function': {
            'name': name,
            'description': description,
            'parameters': {
                'type': 'object',
                'properties': properties,
                'required': required,
                'additionalProperties': False,
            },
        },
    }


SEARCH = _function(
    'search_public_pages',
    'Поиск по публичным страницам текущего сайта: продукция, услуги, цены, контакты и другие разделы.',
    {'query': {'type': 'string', 'description': 'Ключевые слова для поиска на русском, до 240 символов.'}},
    ['query'],
)
SEARCH_APPROVED_DOCUMENTS = _function(
    'search_approved_documents',
    'Поиск по содержимому документов ГАНИН ГРУПП, разрешённых для публичных ответов. '
    'Ссылки на файлы из кабинета недоступны. Ищи по названию документа и ключевым словам вопроса.',
    {'query': {'type': 'string', 'description': 'Название документа или ключевые слова, до 240 символов.'}},
    ['query'],
)
DATASETS = {
    'projects': project_knowledge, 'delivery': delivery_knowledge,
    'documents': document_knowledge, 'vacancies': vacancy_knowledge,
}
CATALOG = _function(
    'read_public_catalog',
    'Актуальный справочник ГАНИН ГРУПП. projects — количество объектов, разбивка по городам и карточки '
    'с прямыми ссылками. delivery — населённые пункты доставки бетона. '
    'documents — опубликованные документы и ссылки на файлы. vacancies — открытые вакансии.',
    {'dataset': {'type': 'string', 'enum': list(DATASETS)}},
    ['dataset'],
)
READ_PAGE = _function(
    'read_public_page',
    'Прочитать полную публичную страницу по точной ссылке на ganin-group.ru или sd2-kmv.ru. '
    'Используй, когда посетитель дал ссылку или нужен полный текст найденной страницы.',
    {'url': {'type': 'string', 'description': 'Точный HTTPS-адрес публичной страницы одного из двух сайтов.'}},
    ['url'],
)
TEAM = _function(
    'read_company_team',
    'Общая команда ГАНИН ГРУПП и Стройдеталь-2: сотрудники, должности, отделы, '
    'опубликованные рабочие телефоны и почта. Единый справочник из базы ГАНИН ГРУПП '
    'для обоих сайтов. Используй для связи с сотрудником или отделом.',
    {}, [],
)
DIRECT_REPLY = _function(
    'reply_without_lookup',
    'Ответить без поиска можно только на приветствие/благодарность, самостоятельный посторонний вопрос '
    'или уточнить непонятный запрос. site_policy — ответ по правилу компании, прямо указанному '
    'в системной инструкции; его не нужно искать в каталоге. Для остальных фактов нужны инструменты чтения. '
    'Не выбирай уточнение, если сведения уже есть в истории.',
    {
        'kind': {'type': 'string', 'enum': ['smalltalk', 'off_topic', 'clarification', 'site_policy']},
        'text': {'type': 'string', 'description': 'Короткий ответ без новых фактов: для site_policy — по системному правилу компании.'},
    },
    ['kind', 'text'],
)
def _product_categories(site):
    return ['overview', *PRODUCT_SECTIONS, *(GANIN_PRODUCT_ROUTES if site == 'ganin' else ())]


def available_tools(site):
    description = (
        'Каталог продукции. overview — направления, concrete — бетон и растворы, precast — ЖБИ, '
        'asphalt — асфальт, aggregates — щебень, песок и другие материалы карьера. '
        'Для конкретного изделия ЖБИ укажи его название или обозначение в query, например ФБС.'
    )
    if site == 'ganin':
        description += ' cement — фасованный цемент, mineral_powder — минеральный порошок, formwork — опалубка UPEX.'
    products = _function(
        'read_product_catalog', description,
        {
            'category': {'type': 'string', 'enum': _product_categories(site)},
            'query': {'type': 'string', 'description': 'Название или марка конкретного изделия ЖБИ.'},
        },
        ['category'],
    )
    tools = [SEARCH, SEARCH_APPROVED_DOCUMENTS, READ_PAGE, products, TEAM, DIRECT_REPLY]
    if site == 'ganin':
        tools.append(CATALOG)
    return tools


def execute_tool(site, function):
    """Validate the requested operation and bound how much public text it returns."""
    try:
        name = function['name']
        arguments = json.loads(function['arguments'])
    except (KeyError, TypeError, ValueError):
        return {'error': 'Некорректные параметры инструмента.'}, []
    if not isinstance(arguments, dict):
        return {'error': 'Некорректные параметры инструмента.'}, []

    query = arguments.get('query')
    if name == 'read_company_team' and not arguments:
        entries = team_knowledge()
    elif name == 'read_public_page' and arguments.keys() == {'url'}:
        url = arguments['url']
        if not isinstance(url, str) or len(url) > 500:
            return {'error': 'Некорректная ссылка.'}, []
        parsed = urlparse(url)
        if (parsed.scheme != 'https' or parsed.netloc not in ('ganin-group.ru', 'sd2-kmv.ru')
                or parsed.query):
            return {'error': 'Допустимы только публичные страницы двух сайтов.'}, []
        canonical = url.split('#', 1)[0].rstrip('/')
        pages = KnowledgePage.objects.filter(
            url__in=(canonical, canonical + '/'), fetched_at__gte=timezone.now() - timedelta(days=7))
        entries = [{'site': row.site, 'title': row.title, 'url': row.url, 'excerpt': row.content}
                   for row in pages]
    elif name in ('search_public_pages', 'search_approved_documents') and arguments.keys() == {'query'} and isinstance(query, str):
        query = query.strip()
        if not query or len(query) > 240:
            return {'error': 'Для поиска нужны ключевые слова до 240 символов.'}, []
        if name == 'search_approved_documents':
            entries = search_approved_documents(query, site)
        else:
            entries = search_pages(query, site=site, limit=5) + search_approved_documents(query, site, limit=3)
    elif name == 'read_public_catalog' and site == 'ganin' and arguments.keys() == {'dataset'}:
        dataset = arguments['dataset']
        if not isinstance(dataset, str) or dataset not in DATASETS:
            return {'error': 'Такого справочника нет.'}, []
        entries = DATASETS[dataset]()
    elif name == 'read_product_catalog' and 'category' in arguments and arguments.keys() <= {'category', 'query'}:
        category = arguments['category']
        query = arguments.get('query', '')
        if (not isinstance(category, str) or category not in _product_categories(site)
                or not isinstance(query, str) or len(query) > 240):
            return {'error': 'Некорректный раздел или запрос каталога.'}, []
        entries = product_knowledge(site, category, query)
    else:
        return {'error': 'Инструмент недоступен или параметры не подходят.'}, []

    results = []
    remaining = MAX_RESULT_CHARS
    for entry in entries:
        size = len(entry['title']) + len(entry['url']) + len(entry['excerpt'])
        if size > remaining:
            break
        results.append(entry)
        remaining -= size
    public_entries = [{key: value for key, value in entry.items() if not key.startswith('cabinet_')}
                      for entry in results]
    return {'entries': public_entries, 'truncated': len(results) < len(entries)}, results
