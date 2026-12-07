"""Private DOCX text preview; no external resources or document markup."""

import zipfile

from django.http import Http404
from lxml import etree


def docx_paragraphs(file):
    try:
        with zipfile.ZipFile(file) as archive:
            info = archive.getinfo("word/document.xml")
            if info.file_size > 20 * 1024 * 1024:
                raise Http404("Document is too large to preview. Download the original instead.")
            parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
            root = etree.fromstring(archive.read(info), parser=parser)
        if root.getroottree().docinfo.doctype:
            raise Http404("Document cannot be previewed. Download the original instead.")
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        paragraphs = []
        for paragraph in root.findall(".//w:p", ns):
            text = "".join(node.text or "" for node in paragraph.findall(".//w:t", ns))
            if text.strip():
                paragraphs.append(text)
        return paragraphs
    except (zipfile.BadZipFile, KeyError, etree.XMLSyntaxError, ValueError, RuntimeError):
        raise Http404("Document cannot be previewed. Download the original instead.") from None
