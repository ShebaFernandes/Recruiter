"""Bounded local-only preview extraction. No database, credentials, networking or AI."""

import io
import json
import re
import sys
from xml.etree import ElementTree
from zipfile import ZipFile


def detect(content, extension):
    if extension == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted or len(reader.pages) > 30:
            raise ValueError("Unsupported PDF")
        text = "\n".join((page.extract_text() or "")[:12000] for page in reader.pages[:8])
    else:
        with ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
            if (
                len(entries) > 2000
                or sum(item.file_size for item in entries) > 25 * 1024 * 1024
                or any(item.flag_bits & 1 for item in entries)
            ):
                raise ValueError("Unsupported DOCX")
            xml = archive.read("word/document.xml")
            if len(xml) > 5 * 1024 * 1024:
                raise ValueError("DOCX too large")
            root = ElementTree.fromstring(xml)
            text = "\n".join(
                "".join(node.itertext()) for node in root.iter() if node.tag.endswith("}p")
            )
    text = text.replace("\x00", "")[:60000]
    from .services import KNOWN_SKILLS, _header_name

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    emails = list(dict.fromkeys(re.findall(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text)))
    name = _header_name(lines[:12])[0] if lines else ""
    phone = re.search(r"(?<!\d)(?:\+\d{1,3}[ -]?)?(?:\d[ -]?){10}(?!\d)", text)
    linkedin = re.search(r"https://(?:www\.)?linkedin\.com/in/[^\s<>]+", text, re.I)

    def label(*labels):
        for key in labels:
            match = re.search(rf"(?im)^\s*{re.escape(key)}\s*:\s*(.+)$", text)
            if match:
                return match[1].strip()[:500]
        return ""

    years = re.search(r"(?i)(\d+(?:\.\d+)?)\s*(?:years?|yrs?)\s+(?:of\s+)?experience", text)
    return {
        "name": name[:180],
        "email": emails[0].lower() if len(emails) == 1 else "",
        "phone": phone[0].strip()[:40] if phone else "",
        "company": label("Current company", "Company"),
        "role": label("Current designation", "Role", "Title"),
        "experience": years[1] if years else "",
        "current_ctc": label("Current CTC"),
        "expected_ctc": label("Expected CTC"),
        "notice": label("Notice period", "Availability"),
        "linkedin": linkedin[0].rstrip(".,)")[:200] if linkedin else "",
        "skills": ", ".join(
            skill for skill in KNOWN_SKILLS if re.search(rf"\b{re.escape(skill)}\b", text, re.I)
        ),
    }


def main():
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (6, 6))
        resource.setrlimit(resource.RLIMIT_AS, (384 * 1024 * 1024, 384 * 1024 * 1024))
    content = sys.stdin.buffer.read(5 * 1024 * 1024 + 1)
    if len(content) > 5 * 1024 * 1024 or sys.argv[1] not in {".pdf", ".docx"}:
        raise ValueError("Invalid input")
    print(json.dumps(detect(content, sys.argv[1]), ensure_ascii=True))


if __name__ == "__main__":
    main()
