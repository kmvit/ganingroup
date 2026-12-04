import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from time import monotonic

from assistant.knowledge import PageParser

from .word import word_paragraphs


HTML_TAG = re.compile(r'<(?:[a-zA-Z][\w:-]*(?=[\s/>])|!doctype\s)', re.I)
MAX_INDEX_CHARS = 300_000


def looks_like_html(text):
    return bool(HTML_TAG.search(text))


def _run(arguments, timeout=12):
    try:
        result = subprocess.run(arguments, capture_output=True, check=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return b''
    return result.stdout


def legacy_word_text(path):
    return _run(['antiword', '-m', 'UTF-8.txt', str(path)]).decode('utf-8', errors='replace')


def _ocr(path, timeout=10):
    return _run(['tesseract', str(path), 'stdout', '-l', 'rus+eng'], timeout).decode(
        'utf-8', errors='replace',
    )


def _pdf_text(path):
    data = _run(['pdftotext', '-layout', str(path), '-'])
    if not data or not shutil.which('tesseract'):
        return data.decode('utf-8', errors='replace')
    pages = data.decode('utf-8', errors='replace').removesuffix('\f').split('\f')
    deadline = monotonic() + 28
    for page, text in enumerate(pages, start=1):
        if text.strip():
            continue
        remaining = deadline - monotonic()
        if remaining <= 0:
            break
        image = _run(
            ['pdftoppm', '-f', str(page), '-l', str(page), '-singlefile',
             '-scale-to', '2300', '-png', str(path)],
            min(remaining, 8),
        )
        if image and (remaining := deadline - monotonic()) > 0:
            pages[page - 1] = _ocr_page(image, remaining)
    return '\n\n'.join(pages)


def _ocr_page(image, remaining):
    with tempfile.NamedTemporaryFile(suffix='.png') as temporary:
        temporary.write(image)
        temporary.flush()
        return _ocr(temporary.name, min(remaining, 10))


def extract_text(*, html='', upload=None, stored_file=None):
    if html:
        if looks_like_html(html):
            parser = PageParser()
            parser.feed(html)
            parser.close()
            text = ''.join(parser.text)
        else:
            text = html
    elif upload:
        try:
            with tempfile.NamedTemporaryFile(suffix=Path(upload.name).suffix.lower()) as temporary:
                for chunk in upload.chunks():
                    temporary.write(chunk)
                temporary.flush()
                text = _file_text(Path(temporary.name))
        finally:
            upload.seek(0)
    elif stored_file:
        text = _file_text(Path(stored_file.path))
    else:
        return ''
    return text.replace('\x00', '').strip()[:MAX_INDEX_CHARS]


def _file_text(path):
    if path.suffix == '.docx':
        if not path.is_file():
            return ''
        with path.open('rb') as file:
            return '\n\n'.join(word_paragraphs(file) or [])
    if path.suffix == '.doc':
        return legacy_word_text(path)
    if path.suffix == '.pdf':
        return _pdf_text(path)
    return _ocr(path)
