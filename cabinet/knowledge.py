import re
from heapq import nlargest

from .models import Document


WORDS = re.compile(r'[\w-]{3,}', re.UNICODE)
STOP_WORDS = {'что', 'где', 'как', 'это', 'или', 'для', 'при', 'есть', 'какие', 'какой',
              'какая', 'можно', 'когда', 'документ', 'документа', 'расскажите'}


def _terms(text):
    words = WORDS.findall(text.casefold().replace('ё', 'е'))
    return {word[:6] for word in words if word not in STOP_WORDS}


def search_approved_documents(query, site, limit=5):
    terms = _terms(query)
    if not terms:
        return []
    ranked = []
    documents = Document.objects.filter(assistant_allowed=True).exclude(assistant_text='')
    for pk, title, text, version in documents.values_list(
        'pk', 'title', 'assistant_text', 'updated_at',
    ).iterator(chunk_size=32):
        title_matches = len(terms & _terms(title))
        matches = []
        # Overlap keeps an answer that crosses a fragment boundary in context.
        for start in range(0, len(text), 1_200):
            excerpt = text[start:start + 1_650].strip()
            body_matches = len(terms & _terms(excerpt))
            score = title_matches * 3 + body_matches * 4
            if score:
                matches.append((score, start, excerpt))
        for score, start, excerpt in nlargest(2, matches, key=lambda row: (row[0], -row[1])):
            ranked.append((score, {
                'site': site, 'title': title, 'url': '', 'excerpt': excerpt,
                'cabinet_document_id': pk, 'cabinet_document_version': version.isoformat(),
            }))
    return [entry for _, entry in nlargest(limit, ranked, key=lambda row: row[0])]


def approved_source_versions(sources):
    ids = {entry['cabinet_document_id'] for entry in sources if 'cabinet_document_id' in entry}
    if not ids:
        return {}
    return {
        pk: version.isoformat()
        for pk, version in Document.objects.filter(pk__in=ids, assistant_allowed=True)
        .exclude(assistant_text='').values_list('pk', 'updated_at')
    }


def source_is_current(source, versions):
    if 'cabinet_document_id' not in source:
        return True
    return versions.get(source['cabinet_document_id']) == source['cabinet_document_version']
