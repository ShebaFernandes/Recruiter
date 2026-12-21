"""Bounded local-only preview extraction. No database, credentials, networking or AI."""

import io
import json
import re
import sys
from xml.etree import ElementTree
from zipfile import ZipFile


class NotResume(ValueError):
    pass


def resume_evidence(text, name, emails, phone, linkedin):
    """Conservative screening, not proof of identity or document intent."""
    headings = [
        r"(?:technical |professional |core |key )?(?:skills|competencies)",
        r"(?:(?:work|professional|employment|relevant|career|internship) )?experience",
        r"(?:employment|work|career) history",
        r"(?:education|academic qualifications?|educational qualifications?)",
        r"(?:(?:personal|selected|academic|key) )?projects",
        r"(?:certifications?|professional qualifications?)",
    ]
    signals = sum(
        bool(re.search(rf"(?im)^\s*(?:{heading})\s*(?::|$)", text)) for heading in headings
    )
    contact = bool(emails or phone or linkedin)
    if not name or not signals or (signals < 2 and not contact):
        raise NotResume("Resume evidence missing")


def detect(content, extension):
    if extension == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted or len(reader.pages) > 30:
            raise ValueError("Unsupported PDF")
        root = reader.trailer["/Root"]
        names = root.get("/Names", {})
        if hasattr(names, "get_object"):
            names = names.get_object()
        if (
            "/AcroForm" in root
            or "/AA" in root
            or "/EmbeddedFiles" in names
            or "/JavaScript" in names
        ):
            raise ValueError("Active/attached content is not accepted")
        action = root.get("/OpenAction", {})
        if hasattr(action, "get_object"):
            action = action.get_object()
        if isinstance(action, dict) and action.get("/S") not in {None, "/GoTo"}:
            raise ValueError("Active content is not accepted")
        for page in reader.pages:
            if "/AA" in page:
                raise ValueError("Active content is not accepted")
            for reference in page.get("/Annots", []):
                annotation = reference.get_object()
                action = annotation.get("/A", {})
                if hasattr(action, "get_object"):
                    action = action.get_object()
                if (
                    "/AA" in annotation
                    or annotation.get("/Subtype") in {"/FileAttachment", "/RichMedia"}
                    or (
                        isinstance(action, dict) and action.get("/S") not in {None, "/URI", "/GoTo"}
                    )
                ):
                    raise ValueError("Active/attached content is not accepted")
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
            names = {item.filename.lower() for item in entries}
            required = {"[content_types].xml", "_rels/.rels", "word/document.xml"}
            if not required.issubset(names) or any(
                (name.endswith(".bin") and not name.startswith("word/printersettings/"))
                or name.endswith((".exe", ".js", ".pdf"))
                or "/embeddings/" in name
                for name in names
            ):
                raise ValueError("Not a plain DOCX document")
            types = archive.read("[Content_Types].xml")
            if b"macroenabled" in types.lower() or b"vba" in types.lower():
                raise ValueError("Macros are not accepted")
            if b"wordprocessingml.document.main+xml" not in types:
                raise ValueError("Not a DOCX document")
            xml = archive.read("word/document.xml")
            if len(xml) > 5 * 1024 * 1024:
                raise ValueError("DOCX too large")
            root = ElementTree.fromstring(xml)
            text = "\n".join(
                "".join(node.itertext()) for node in root.iter() if node.tag.endswith("}p")
            )
    text = text.replace("\x00", "")[:60000]
    from .services import LOCATIONS, _education_rows, _header_name, _parse_resume_text, _profile_url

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

    resume_evidence(text, name, emails, phone, linkedin)

    # The canonical deterministic career parser handles ordinary dated job headings.
    career = _parse_resume_text(text, "resume" + extension, [], {}, [])
    summary = str(career.get("summary") or "")
    declared = re.search(
        r"(?i)\b(?:with|over|around|about|approximately|total(?: of)?)\s+"
        r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\b",
        summary,
    )
    experience = declared[1] if declared else career.get("total_experience")
    location = label("Current location", "Location", "Based in") or career.get("location", "")
    if not location:
        # Explicit header location only; never infer current city from a college/job.
        known = {place.casefold() for place in LOCATIONS} | {
            "india",
            "singapore",
            "united states",
            "united kingdom",
            "canada",
            "australia",
            "germany",
            "united arab emirates",
            "uae",
        }
        for line in lines[:5]:
            for part in line.split("|"):
                if part.strip().casefold() in known:
                    location = part.strip()
                    break
            if location:
                break
    # Bound education before later achievements, awards and other sections.
    education_lines = []
    inside = False
    for line in lines:
        if re.fullmatch(r"(?i)(?:education|academic background|qualifications)\s*:?", line):
            inside = True
            education_lines.append("Education")
            continue
        if inside and (
            re.fullmatch(
                r"(?i)(?:achievements?|awards?|certifications?|projects?|interests?|"
                r"languages?|references?|volunteering|(?:professional |work )?experience)\s*:?",
                line,
            )
            or re.match(
                r"(?i)^(?:(?:(?:current|expected|present|desired|annual|monthly)\s+){0,2}"
                r"(?:ctc|salary|compensation)(?:\s+(?:details|expectations|and benefits))?"
                r"|notice\s+period(?:\s*/\s*availability)?|availability)"
                r"(?:\s*\([^)]{1,24}\))?\s*(?=[:=\-–—₹$\d]|$)",
                line,
            )
        ):
            break
        if inside:
            education_lines.append(line)
    education = (
        _education_rows("\n".join(education_lines), education_lines) if education_lines else []
    )
    return {
        "name": name[:180],
        "email": emails[0].lower() if len(emails) == 1 else "",
        "phone": phone[0].strip()[:40] if phone else "",
        "company": str(career.get("current_company") or label("Current company", "Company"))[:180],
        "role": str(career.get("headline") or label("Current designation", "Role", "Title"))[:240],
        "experience": str(experience) if experience is not None else "",
        "current_ctc": label("Current CTC"),
        "expected_ctc": label("Expected CTC"),
        "notice": label("Notice period", "Availability"),
        "linkedin": _profile_url(text, "linkedin.com")[:200],
        "github": _profile_url(text, "github.com")[:200],
        "location": str(location)[:120],
        "summary": summary[:2000],
        "education": "\n".join(education)[:2000],
        "skills": ", ".join(career.get("skills") or []),
    }


def main():
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (6, 6))
        resource.setrlimit(resource.RLIMIT_AS, (384 * 1024 * 1024, 384 * 1024 * 1024))
    content = sys.stdin.buffer.read(5 * 1024 * 1024 + 1)
    if len(content) > 5 * 1024 * 1024 or sys.argv[1] not in {".pdf", ".docx"}:
        raise ValueError("Invalid input")
    try:
        details = detect(content, sys.argv[1])
    except NotResume:
        details = {"_rejected": "not_resume"}
    print(json.dumps(details, ensure_ascii=True))


if __name__ == "__main__":
    main()
