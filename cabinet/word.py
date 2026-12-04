from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile


MAX_XML_SIZE = 4 * 1024 * 1024
WORD_NAMESPACES = (
    'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'http://purl.oclc.org/ooxml/wordprocessingml/main',
)


class DocumentTreeBuilder(ElementTree.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ValueError('DOCTYPE is not allowed')


def is_docx(file):
    try:
        with ZipFile(file) as archive:
            return 'word/document.xml' in archive.namelist()
    except (BadZipFile, OSError):
        return False


def word_paragraphs(file):
    """Return the main DOCX text, or None if the preview is unavailable."""
    try:
        with ZipFile(file) as archive:
            with archive.open('word/document.xml') as xml:
                data = xml.read(MAX_XML_SIZE + 1)
        if len(data) > MAX_XML_SIZE:
            return None
        parser = ElementTree.XMLParser(target=DocumentTreeBuilder())
        root = ElementTree.fromstring(data, parser=parser)
    except (BadZipFile, RuntimeError, OSError, KeyError, ValueError, NotImplementedError,
            ElementTree.ParseError):
        return None

    for namespace in WORD_NAMESPACES:
        word = f'{{{namespace}}}'
        if root.tag == f'{word}document':
            return [
                ''.join(node.text or '' for node in paragraph.iter(f'{word}t'))
                for paragraph in root.iter(f'{word}p')
            ]
    return None
