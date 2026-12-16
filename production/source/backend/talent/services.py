import re
import shutil
import subprocess
import tempfile
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from django.conf import settings
from docx import Document
from pypdf import PdfReader

KNOWN_SKILLS = [
    "Python",
    "Django",
    "Java",
    "Spring Boot",
    "Kafka",
    "Go",
    "Node.js",
    "React",
    "TypeScript",
    "AWS",
    "Kubernetes",
    "PostgreSQL",
    "Redis",
    "Microservices",
    "SQL",
    "MySQL",
    "MongoDB",
    "Docker",
    "Terraform",
    "GCP",
    "Azure",
    "JavaScript",
    "HTML",
    "CSS",
    "C++",
    "C#",
    ".NET",
    "Ruby",
    "PHP",
    "Swift",
    "Kotlin",
    "Scala",
    "Rust",
    "Angular",
    "Vue.js",
    "Git",
    "CI/CD",
    "Jenkins",
    "GraphQL",
    "Figma",
    "Excel",
    "Salesforce",
    "Tableau",
    "Power BI",
    "Linux",
    "Spark",
    "Airflow",
]
RESUME_SKILLS = [
    "Agentic AI",
    "Generative AI",
    "Distributed Systems",
    "Platform Engineering",
    "AI Strategy",
    "LangGraph",
    "Machine Learning",
    *KNOWN_SKILLS,
]
RESUME_RAW_TEXT_LIMIT = 50_000
OCR_REQUIRED_MARKER = '[LOCAL_OCR_REQUIRED_PAGE]'
OCR_USED_MARKER = '[LOCAL_OCR_TEXT_PAGE]'
LOCATIONS = [
    "Bengaluru",
    "Pune",
    "Hyderabad",
    "Chennai",
    "Mumbai",
    "Delhi",
    "Gurgaon",
    "Gurugram",
    "Remote",
]
SECTION_HEADINGS = {
    "experience",
    "work experience",
    "professional experience",
    "employment history",
    "work history",
    "career history",
    "employment experience",
    "career experience",
    "industry experience",
    "relevant experience",
    "selected experience",
    "professional background",
    "professional journey",
    "internship experience",
    "internships",
    "education",
    "academic background",
    "qualifications",
    "skills",
    "technical skills",
    "projects",
    "certifications",
    "summary",
    "professional summary",
    "summary statement",
    "profile highlights",
    "core expertise",
    "publications talks  recognition",
}
EXPERIENCE_HEADINGS = {
    "experience",
    "work experience",
    "professional experience",
    "employment history",
    "work history",
    "career history",
    "employment experience",
    "career experience",
    "industry experience",
    "relevant experience",
    "selected experience",
    "professional background",
    "professional journey",
    "internship experience",
    "internships",
}
EDUCATION_HEADINGS = {"education", "academic background", "qualifications"}
MONTH_PATTERN = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?)"
)
DATE_VALUE_PATTERN = (
    rf"(?:{MONTH_PATTERN}\.?\s+\d{{4}}|{MONTH_PATTERN}\.?\s*['’‘]\s*\d{{2}}(?:\d{{2}})?|"
    rf"\d{{1,2}}[/-]\d{{4}}|"
    rf"\d{{4}}[/-]\d{{1,2}}|\d{{4}})"
)
OPEN_END_PATTERN = r"present|current|now|till\s*date|till\s*now|to\s*date|ongoing"
OPEN_END_RE = re.compile(rf"^(?:{OPEN_END_PATTERN})$", re.IGNORECASE)
DATE_RANGE_PATTERN = re.compile(
    rf"(?P<start>{DATE_VALUE_PATTERN})\s*(?:-|–|—|to)\s*"
    rf"(?P<end>{OPEN_END_PATTERN}|{DATE_VALUE_PATTERN}|\d{{2}})(?!\d)",
    re.IGNORECASE,
)


def read_docx(file_obj):
    """Bound decompression before reading an uploaded Office document."""
    file_obj.seek(0)
    try:
        with ZipFile(file_obj) as archive:
            entries = archive.infolist()
            if len(entries) > 2048 or sum(entry.file_size for entry in entries) > 40 * 1024 * 1024:
                raise ValueError("Document is too complex to preview safely.")
    except BadZipFile as exc:
        raise ValueError("Unreadable DOCX document.") from exc
    file_obj.seek(0)
    return Document(file_obj)


def _append_right_column_sections(text):
    """Add a reading-order view when a PDF places career history in a right column."""
    lines = text.splitlines()
    additions = []
    heading_pattern = re.compile(
        r"(?i)\b(professional experience|employment history|work experience|work history|"
        r"career experience|industry experience|relevant experience|selected experience|"
        r"professional background|"
        r"professional journey|internship experience|internships)\b"
    )
    for index, line in enumerate(lines):
        match = heading_pattern.search(line)
        if not match or not line[: match.start()].strip():
            continue
        column = match.start()
        section = [match.group(1)]
        for following in lines[index + 1 :]:
            value = following[column:].strip() if len(following) > column else ""
            if not value:
                continue
            heading, _ = _heading_and_tail(value)
            if heading and heading not in EXPERIENCE_HEADINGS:
                break
            section.append(value)
        if len(section) > 1:
            additions.extend(section)
    return text + ("\n" + "\n".join(additions) if additions else "")


def _local_ocr_pdf(file_obj, pages):
    """OCR only textless pages, locally and within fixed resource bounds."""
    if (not settings.configured or not settings.RESUME_LOCAL_OCR_ENABLED
            or len(pages) > settings.RESUME_LOCAL_OCR_MAX_PAGES):
        return {}
    if not shutil.which('pdftoppm') or not shutil.which('tesseract'):
        return {}
    file_obj.seek(0, 2)
    size = file_obj.tell()
    if size > settings.RESUME_LOCAL_OCR_MAX_FILE_BYTES:
        return {}
    file_obj.seek(0)
    with tempfile.TemporaryDirectory(prefix='enter-resume-ocr-') as scratch:
        source = Path(scratch) / 'source.pdf'
        source.write_bytes(file_obj.read(settings.RESUME_LOCAL_OCR_MAX_FILE_BYTES + 1))
        if source.stat().st_size != size:
            return {}
        results = {}
        for page_index in pages:
            target = Path(scratch) / f'page-{page_index + 1}'
            try:
                subprocess.run([
                    'pdftoppm', '-f', str(page_index + 1), '-l', str(page_index + 1),
                    '-scale-to', '1800', '-png', '-singlefile', str(source), str(target),
                ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    timeout=settings.RESUME_LOCAL_OCR_TIMEOUT_SECONDS)
                image = target.with_suffix('.png')
                if not image.is_file() or image.stat().st_size > 12_000_000:
                    continue
                output = subprocess.run([
                    'tesseract', str(image), 'stdout', '-l', 'eng', '--psm', '6',
                ], check=True, capture_output=True,
                    timeout=settings.RESUME_LOCAL_OCR_TIMEOUT_SECONDS)
            except (OSError, subprocess.SubprocessError):
                continue
            text = output.stdout[:12_000].decode('utf-8', errors='ignore').strip()
            if text:
                results[page_index] = text
        return results


def _pdf_readability(text):
    """Score readable words, not byte count (broken font maps often add spaces)."""
    words = len(re.findall(r'(?u)\b\w{3,}\b', text))
    role_lines = sum(_looks_like_role(line) for line in text.splitlines())
    return words, role_lines


def _dated_role_count(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    section = _section_lines(lines, EXPERIENCE_HEADINGS) or _unheaded_employment_lines(lines)
    return len(PIPE_EXPERIENCE_PATTERN.findall(text)) + len(
        _standard_experiences(lines, section)
    )


def _poppler_pdf_text(file_obj):
    """Use the packaged local extractor as a bounded second text view, never OCR."""
    if not shutil.which('pdftotext'):
        return ''
    file_obj.seek(0, 2)
    size = file_obj.tell()
    if size > 8 * 1024 * 1024:
        return ''
    file_obj.seek(0)
    try:
        output = subprocess.run(
            ['pdftotext', '-layout', '-', '-'],
            input=file_obj.read(size + 1), capture_output=True, check=True, timeout=12,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ''
    if len(output) > 500_000:
        return ''
    return output.decode('utf-8', errors='replace')


def extract_text(file_obj, filename):
    extension = Path(filename).suffix.lower()
    file_obj.seek(0)
    if extension == ".pdf":
        reader = PdfReader(file_obj)
        if len(reader.pages) > 100:
            raise ValueError("Resume exceeds the safe page limit.")
        parts, characters, textless_pages = [], 0, []
        for index, page in enumerate(reader.pages):
            # Layout mode keeps columns separated and makes employer/title/date
            # associations materially less ambiguous. Some older or malformed
            # PDFs cannot use it, so retain the bounded plain-text fallback.
            try:
                text = page.extract_text(
                    extraction_mode="layout", layout_mode_space_vertically=False
                ) or ""
            except (TypeError, ValueError, KeyError, IndexError):
                text = page.extract_text() or ""
            if len(re.sub(r'\W', '', text)) < 40:
                textless_pages.append(index)
            text = _append_right_column_sections(text)
            characters += len(text)
            if characters > 500_000:
                raise ValueError("Resume exceeds the safe text limit.")
            parts.append(text)
        # A font's character map can split words in pypdf while Poppler still
        # recovers readable employer and title words. Prefer a clearly better
        # local view; keep the existing page-level OCR guard for textless pages.
        if not textless_pages:
            current_text = "\n".join(parts)
            alternative = _poppler_pdf_text(file_obj)
            current_words, current_role_lines = _pdf_readability(current_text)
            alternate_words, alternate_role_lines = _pdf_readability(alternative)
            if (alternate_words >= max(80, current_words * 1.4)
                    and _dated_role_count(alternative) >= _dated_role_count(current_text)
                    and alternate_role_lines > current_role_lines):
                return alternative
        if textless_pages:
            recognized = _local_ocr_pdf(file_obj, textless_pages)
            for index in textless_pages:
                parts[index] = (
                    recognized[index] + '\n' + OCR_USED_MARKER if index in recognized
                    else parts[index] + '\n' + OCR_REQUIRED_MARKER
                )
        return "\n".join(parts)
    if extension == ".docx":
        document = read_docx(file_obj)
        lines = []
        for block in document.iter_inner_content():
            if hasattr(block, "text"):
                lines.extend(block.text.splitlines())
                continue
            for row in block.rows:
                # Layout tables often contain whole sections in one cell. Keep
                # paragraph boundaries so headings, titles and dates stay distinct.
                cells = [cell.text.strip() for cell in row.cells]
                populated = list(dict.fromkeys(cell for cell in cells if cell))
                if any("\n" in cell for cell in populated):
                    for cell in populated:
                        lines.extend(line.strip() for line in cell.splitlines() if line.strip())
                elif populated:
                    lines.append(" | ".join(populated))
        return "\n".join(lines)
    return file_obj.read().decode("utf-8", errors="ignore")


def _value_after_label(text, label):
    match = re.search(rf"(?im)^\s*{re.escape(label)}\s*:\s*(.+)$", text)
    return match.group(1).strip() if match else ""


def _profile_url(text, host):
    match = re.search(rf"(?i)(?:https?://)?(?:www\.)?{re.escape(host)}/[^\s,;]+", text)
    if not match:
        return ""
    value = match.group(0).rstrip(".)],")
    return value if value.lower().startswith(("http://", "https://")) else f"https://{value}"


def _heading(value):
    return " ".join(re.sub(r"[^a-z ]", " ", value.lower()).split())


@lru_cache(maxsize=1)
def _section_heading_patterns():
    """Compile fixed headings once; never cache candidate text."""
    return tuple(
        (heading, re.compile(rf"(?i)^\s*{re.escape(heading)}\s*(?:[:|]\s*(.*))?$"))
        for heading in sorted(SECTION_HEADINGS, key=len, reverse=True)
    )


def _heading_and_tail(value):
    """Return a bounded section heading, including common qualified headings."""
    stripped = value.strip().lstrip("�• ")
    if re.match(r"(?i)^work experience\s+\d+\+?\s+years?\b.*$", stripped):
        return "work experience", ""
    # Letter-spaced section labels are common in designed PDF exports. Match
    # only known headings so ordinary names and prose are never collapsed.
    compact = re.sub(r"\s+", "", stripped).casefold()
    if re.fullmatch(r"[A-Za-z]+(?:\s+[A-Za-z]+)*", stripped):
        for heading in SECTION_HEADINGS:
            if compact == heading.replace(" ", ""):
                return heading, ""
    for heading, pattern in _section_heading_patterns():
        match = pattern.match(stripped)
        if match:
            return heading, (match.group(1) or "").strip()
    # Resumes frequently qualify headings (for example, a selected employment
    # section). Only standalone, short heading-shaped lines qualify; job rows,
    # dates and prose never become section boundaries.
    if stripped.endswith((".", "!", "?")):
        return "", ""
    candidate = stripped.strip("•|:–—- ")
    heading = _heading(candidate)
    if (len(candidate) <= 70 and 1 <= len(heading.split()) <= 6
            and not re.search(r"\d|[@|]", candidate)
            and not _looks_like_role(candidate)):
        if re.search(r"\b(experience|employment|internships?)\b", heading) and not re.search(
            r"\b(projects?|years?|academic|education)\b", heading
        ):
            return "experience", ""
        if re.search(r"\b(?:work|career)\s+history\b", heading):
            return "experience", ""
        if re.search(r"\b(?:projects?|education|skills|certifications?|awards?)\b", heading):
            return "projects", ""
    return "", ""


def _header_name(lines):
    """Use a name anchored in the document header, never an arbitrary first line."""
    if not lines:
        return ""
    header = "\n".join(lines[:6])
    explicit = _value_after_label(header, "Name")
    if explicit and len(explicit.split()) <= 5 and not _looks_like_role(explicit):
        return explicit, "explicit_header"
    first = lines[0].strip()
    words = first.replace("-", " ").replace("'", " ").split()
    if (2 <= len(words) <= 4 and len(first) <= 80
            and all(word.isalpha() for word in words)
            and not _looks_like_role(first)
            and not _heading_and_tail(first)[0]):
        return first, "inferred_header"
    return "", "none"


def _section_lines(lines, headings):
    for index, line in enumerate(lines):
        heading, tail = _heading_and_tail(line)
        if heading not in headings:
            continue
        section = [tail] if tail else []
        for value in lines[index + 1 :]:
            next_heading, _ = _heading_and_tail(value)
            if next_heading:
                break
            section.append(value)
        return section
    return []


def _resume_date(value):
    # Normalize the optional four-letter abbreviation without corrupting
    # the full month name ("September" previously became "Sepember").
    normalized = re.sub(r"(?i)^sept(?=\s)", "Sep", value.strip().replace(".", ""))
    abbreviated = re.fullmatch(rf"({MONTH_PATTERN})\s*['’‘]\s*(\d{{2}}|\d{{4}})", normalized, re.I)
    if abbreviated:
        month, year = abbreviated.groups()
        month = re.sub(r'(?i)^sept$', 'Sep', month)
        normalized = f'{month} {year}'
        if len(year) == 2:
            for date_format in ('%b %y', '%B %y'):
                try:
                    date = datetime.strptime(normalized, date_format).date()
                    return date.replace(day=1).isoformat()
                except ValueError:
                    continue
    for date_format in ("%b %Y", "%B %Y", "%m/%Y", "%m-%Y", "%Y-%m", "%Y/%m", "%Y"):
        try:
            return datetime.strptime(normalized, date_format).date().replace(day=1).isoformat()
        except ValueError:
            continue
    return None


def _looks_like_role(value):
    return bool(
        re.search(
            r"(?i)\b(engineer|developer|manager|designer|analyst|consultant|architect|"
            r"lead|specialist|intern|director|officer|scientist|researcher|writer|"
            r"administrator|associate|assistant|advisor|mentor|founder|co-founder|ceo|cto|coo|cfo|"
            r"president|vp|vice president|head|principal|partner|chief|owner)\b",
            value,
        )
    )


def _role_and_company(values):
    cleaned = [value.strip(" |•-–—") for value in values if value.strip(" |•-–—")]
    cleaned = [value for value in cleaned if not DATE_RANGE_PATTERN.fullmatch(value)]
    if not cleaned:
        return "", ""
    at_match = re.match(r"(?i)^(.+?)\s+(?:at|@)\s+(.+)$", cleaned[-1])
    if at_match:
        return at_match.group(1).strip(), at_match.group(2).strip()
    if len(cleaned) < 2:
        return "", ""
    first, second = cleaned[-2:]
    if _looks_like_role(second) and not _looks_like_role(first):
        return second, first
    return first, second


def _concise_role(value):
    """Accept a title, never an achievement sentence that happens to mention engineers."""
    value = value.strip(" |•-–—(")
    if re.match(
        r"(?i)^(built|led|architected|shipped|delivered|managed|developed|created|"
        r"responsible|owned|improved|drove|handling|scoring)\b",
        value,
    ):
        return ""
    value = re.split(r"\s[—–]\s(?=(?:C/|built|responsible))", value, flags=re.I)[0]
    value = re.split(r"\.\s", value)[0].strip()
    if len(value) > 125 or len(value.split()) > 18:
        return ""
    if _looks_like_role(value) or re.search(
        r"(?i)\b(AVP|VP|CTO|CEO|head|president|engineering|leadership)\b", value
    ):
        return value
    return ""


def _layout_header_role(line):
    """Read a title followed by a separate, widely spaced PDF location column."""
    parts = re.split(r"\s{3,}", line.strip())
    if len(parts) != 2 or len(parts[1]) > 80 or DATE_RANGE_PATTERN.search(parts[1]):
        return ""
    if _looks_like_role(parts[1]):
        return ""
    return _concise_role(parts[0])


def _plausible_employer_line(value):
    if re.match(r'^[•●▪∠*–—-]', value.strip()):
        return False
    value = value.strip(' |•-–—')
    if (not value or len(value) > 180 or DATE_RANGE_PATTERN.search(value)
            or value.endswith(('.', '!', ':'))):
        return False
    if re.match(
        r'(?i)^(?:built|led|developed|delivered|managed|transitioned|responsible|'
        r'provided|established|implemented|spearheaded)\b', value
    ) or len(value.split()) > 18:
        return False
    if not _looks_like_role(value):
        return True
    # Company names can contain title words, such as "Developer Tools".
    return bool(re.search(
        r'(?i)\b(?:labs?|systems?|works?|tools?|technolog(?:y|ies)|'
        r'solutions?|group|studio|analytics|software|services?)\b', value
    ))


def _employment_header(value):
    """Prefer explicit employer separators over dashes inside a title."""
    if '|' in value or re.search(r'\s(?:at|@)\s', value, re.I):
        role, company = _role_and_company(value.split('|'))
        return _concise_role(role), company.strip(' ,')
    parts = re.split(r'\s+[–—]\s+', value)
    if len(parts) >= 2:
        return _concise_role(' – '.join(parts[:-1])), parts[-1].strip(' ,')
    return '', ''


def _vertical_employment_dates(section):
    """Pair adjacent numeric date-column cells only beside an explicit job header.

    Both bounds must be present. Keep the original source lines as evidence;
    sorting these two explicit dates does not infer an unstated employment date.
    """
    section = list(section)
    numeric = r'(?P<date>\d{2}/\d{4})\s+(?P<tail>.+)'
    for index in range(len(section) - 1):
        first = re.fullmatch(numeric, section[index])
        second = re.fullmatch(r'(?P<date>\d{2}/\d{4})(?:\s+(?P<tail>.*))?', section[index + 1])
        if not first or not second:
            continue
        if second['tail'] and not re.match(r'^[•●▪∠*–—-]', second['tail']):
            continue  # Another dated title is a new job, not this job's bound.
        header = first['tail']
        # Narrowly repair missing spaces at camel-case boundaries in a title.
        parts = header.split(',', 1)
        if len(parts) != 2:
            continue
        role = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', parts[0])
        if not _concise_role(role) or not _plausible_employer_line(parts[1]):
            continue
        dates = [(value, _resume_date(value)) for value in (first['date'], second['date'])]
        if any(date is None for _, date in dates):
            continue
        dates.sort(key=lambda item: item[1])
        section[index] = f'{role} | {parts[1]} | {dates[0][0]} - {dates[1][0]}'
        section[index + 1] = second['tail'] or ''
    return section


def _range_dates(match):
    start_value, end_value = match.group("start", "end")
    if re.fullmatch(r"\d{2}", end_value):
        parsed_start = _resume_date(start_value)
        start_year = parsed_start[:4] if parsed_start else start_value[-4:]
        century = start_year[:2]
        candidate = century + end_value
        # A two-digit end year normally continues the start year's century
        # ("2016-18" -> 2018), but a range like "1999-00" means 2000, not
        # 1900: if staying in the same century would put the end before the
        # start, roll forward to the next century instead.
        if century.isdigit() and start_year.isdigit() and int(candidate) < int(start_year):
            century = str(int(century) + 1).zfill(2)
        end_value = century + end_value
    return _resume_date(start_value), (
        None if OPEN_END_RE.fullmatch(end_value.strip()) else _resume_date(end_value)
    )


def _table_date_range(line):
    """Turn separate DOCX table date cells into the same explicit range grammar.

    Date cells are not always adjacent -- a location or employment-type cell can
    sit between the start and end date. Pair the first start-shaped cell with the
    nearest later end-shaped cell instead of requiring them next to each other.
    """
    cells = [cell.strip() for cell in line.split("|")]
    if len(cells) < 4:
        return line
    end_pattern = rf"(?:{OPEN_END_PATTERN}|{DATE_VALUE_PATTERN}|\d{{2}})"
    for start_index in range(1, len(cells) - 1):
        start = cells[start_index]
        if not re.fullmatch(DATE_VALUE_PATTERN, start, re.I):
            continue
        for end_index in range(start_index + 1, len(cells)):
            end = cells[end_index]
            if re.fullmatch(end_pattern, end, re.I):
                return " | ".join(
                    cells[:start_index] + [f"{start} - {end}"] + cells[end_index + 1:]
                )
            if re.fullmatch(DATE_VALUE_PATTERN, end, re.I):
                # A second start-shaped cell before any end-shaped cell means this
                # row's dates aren't a single simple range -- stop at this pair.
                break
    return line


def _employment_details(value, role=""):
    employment_type = next(
        (
            label
            for label, pattern in (
                ("Full-time", r"\bfull[ -]?time\b"),
                ("Part-time", r"\bpart[ -]?time\b"),
                ("Contract", r"\bcontract(?:or)?\b"),
                ("Internship", r"\binternship\b"),
                ("Freelance", r"\bfreelance\b"),
            )
            if re.search(pattern, value, re.I)
        ),
        "",
    )
    if not employment_type and any(
        re.search(r"\b(?:intern|internship)\s*\)?\s*(?:$|[-–—:])", title.strip(), re.I)
        for title in re.split(r"[|/;]", role)
    ):
        employment_type = "Internship"
    location = ""
    location_match = re.search(
        r"(?i)(?:\||·)\s*([^|·]{2,80}(?:,\s*[A-Za-z]{2,40})?)\s*$", value
    )
    if location_match and not DATE_RANGE_PATTERN.search(location_match.group(1)):
        candidate = location_match.group(1).strip()
        if any(re.search(rf"(?i)\b{re.escape(place)}\b", candidate) for place in LOCATIONS) or (
            "," in candidate and len(candidate.split()) <= 5
        ):
            location = candidate
    return employment_type, location


def _standard_experiences(lines, original_section=None):
    if original_section is None:
        original_section = _section_lines(lines, EXPERIENCE_HEADINGS)
    section = _vertical_employment_dates([_table_date_range(line) for line in original_section])
    for index, line in enumerate(section):
        since = re.fullmatch(rf'(?i)since\s+({DATE_VALUE_PATTERN})\s*\|\s*(.+)', line)
        if since:
            section[index] = f'{since[1]} - Present | {since[2]}'
    # Separate employer/title/date lines belong to the next role, never to the
    # previous role's achievements. Only explicit adjacent dated headers qualify.
    header_starts = set()
    for date_index in range(2, len(section)):
        if DATE_RANGE_PATTERN.fullmatch(section[date_index]):
            next_role, next_company = _role_and_company(section[date_index - 2 : date_index])
            if _concise_role(next_role) and next_company:
                header_starts.add(date_index - 2)
    experiences = []
    employer = ""
    employer_tenure = None
    for index, line in enumerate(section):
        if PIPE_EXPERIENCE_PATTERN.fullmatch(original_section[index]):
            continue  # Already parsed as one complete, structured Work row.
        matches = list(DATE_RANGE_PATTERN.finditer(line))
        if not matches:
            continue
        for number, match in enumerate(matches):
            prefix = line[matches[number - 1].end() if number else 0 : match.start()]
            layout_gap = len(prefix) - len(prefix.rstrip())
            prefix = prefix.lstrip(" |•·-–—)").rstrip(" |•·-–—(")
            start_date, end_date = _range_dates(match)
            description_start = index + 1
            role, company = "", ""
            suffix = line[match.end():].strip(" |•·-–—")
            if (prefix and not _concise_role(prefix) and start_date
                    and index + 1 < len(section)
                    and DATE_RANGE_PATTERN.search(section[index + 1])
                    and _concise_role(DATE_RANGE_PATTERN.sub('', section[index + 1]))):
                # Employer tenure followed by explicitly dated promotions is
                # context, never an extra appointment spanning all promotions.
                employer = re.split(r"\s·\s|\s+India['’]s\b", prefix)[0].strip()
                employer_tenure = (start_date, end_date, employer)
                continue
            previous_header = _employment_header(section[index - 1]) if index else ('', '')
            explicit_header = _employment_header(prefix)
            previous_employer = re.split(r'\s{3,}', section[index - 1])[0] if index else ''
            if (previous_header[0] and previous_header[1]
                    and (not prefix or not _concise_role(prefix))
                    and not DATE_RANGE_PATTERN.search(section[index - 1])):
                # A wrapped header may leave only its location next to the dates.
                role, company = previous_header
            elif (prefix and layout_gap >= 3 and _concise_role(prefix)
                  and '|' not in prefix and not re.search(r'\s(?:at|@)\s', prefix, re.I)
                  and index + 1 < len(section)
                  and _plausible_employer_line(section[index + 1])
                  and not _concise_role(section[index + 1])):
                role = _concise_role(prefix)
                company = section[index + 1].strip()
                description_start = index + 2
            elif (prefix and _concise_role(prefix) and '|' not in prefix
                  and not re.search(r'\s(?:at|@)\s', prefix, re.I)
                  and previous_employer and _plausible_employer_line(previous_employer)
                  and not _concise_role(previous_employer)):
                # Employer/location row followed by title/date row. A title's
                # "– Service Delivery" is not another company.
                role = _concise_role(prefix)
                company = re.split(r'\s{3,}', previous_employer)[0].strip()
            elif (prefix and _concise_role(prefix) and not explicit_header[1]
                  and employer and index > 0
                  and DATE_RANGE_PATTERN.search(section[index - 1])
                  and _concise_role(DATE_RANGE_PATTERN.sub('', section[index - 1]))):
                # Adjacent dated titles share the explicit employer above them
                # (for example a developer role preceded by an internship).
                role, company = _concise_role(prefix), employer
            elif explicit_header[0] and explicit_header[1]:
                role, company = explicit_header
            elif (not prefix and suffix and _plausible_employer_line(suffix)
                    and index + 1 < len(section)
                    and _concise_role(section[index + 1])):
                # Some exports place dates first, then employer, with the role
                # on the next line. Preserve that explicit three-part header.
                role = _concise_role(section[index + 1])
                company = suffix
                description_start = index + 2
            elif (employer_tenure and prefix and _concise_role(prefix)
                  and '|' not in prefix and not re.search(r'\s(?:at|@)\s', prefix, re.I)
                  and start_date and (start_date >= employer_tenure[0]
                      or (re.fullmatch(r'\d{4}', match.group('start').strip())
                          and start_date[:4] == employer_tenure[0][:4]))
                  and (employer_tenure[1] is None or (
                      end_date and end_date <= employer_tenure[1]))):
                # A dated employer umbrella anchors its promotions. A dash inside
                # the role is a specialism, not a new employer called "Engineering".
                role, company = prefix, employer_tenure[2]
            elif (len(inline_parts := re.split(r"\s+[–—]\s+", prefix)) >= 2
                  and _concise_role(" – ".join(inline_parts[:-1]))):
                role = " – ".join(inline_parts[:-1])
                company = inline_parts[-1]
            elif "|" in prefix or re.search(r"\s(?:at|@)\s", prefix, re.I):
                role, company = _role_and_company(prefix.split("|"))
                role = _concise_role(role)
                if not role:
                    parts = [part.strip() for part in prefix.split('|') if part.strip()]
                    if len(parts) == 1 and _concise_role(parts[0]):
                        role = _concise_role(parts[0])
                        company = employer
                        if index > 0:
                            previous = section[index - 1].strip()
                            if _plausible_employer_line(previous):
                                company = previous
                    elif len(parts) == 1:
                        employer = parts[0]
            elif (prefix and layout_gap >= 3 and _concise_role(prefix)
                  and index + 1 < len(section)
                  and _plausible_employer_line(section[index + 1])
                  and not _concise_role(section[index + 1])):
                role = _concise_role(prefix)
                company = section[index + 1].strip()
                description_start = index + 2
            elif prefix and layout_gap >= 3 and index + 1 < len(section):
                next_line = section[index + 1]
                role = _layout_header_role(next_line) or _concise_role(
                    next_line.split('|', 1)[0]
                )
                if role:
                    company = prefix
                    description_start = index + 2
            elif prefix and _concise_role(prefix):
                role = _concise_role(prefix)
                company = employer
                # Some PDF exporters put an undated employer on one line and the
                # role plus date range on the next. Keep that explicit adjacency;
                # never infer an employer from a description farther away.
                if index > 0:
                    previous = section[index - 1].strip(" |•-–—")
                    if _plausible_employer_line(previous):
                        company = re.split(r'\s{3,}', previous)[0]
                        employer = company
            elif prefix:
                # Employer-level tenure can contain several dated promotions. Remember
                # its employer, but do not count the umbrella tenure as another job.
                employer = re.split(r"\s·\s|\s+India['’]s\b", prefix)[0].strip()
                employer_tenure = (start_date, end_date, employer) if start_date else None
                company = employer
                if index + 1 < len(section):
                    next_line = section[index + 1]
                    if not DATE_RANGE_PATTERN.search(next_line):
                        role = _concise_role(next_line.split("|")[0]) or _layout_header_role(
                            next_line
                        )
                        if role:
                            description_start = index + 2
            else:
                role, company = _role_and_company(section[max(0, index - 2) : index])
                role = _concise_role(role)
                # A promotion often follows an achievement or an undated
                # progression note. Those lines are not new employers -- but
                # only when no employer was actually named: an explicit "Role
                # at Company" on the preceding line must never be overridden
                # by a carried-over employer from an earlier, different role.
                preceding = section[index - 2].strip() if index >= 2 else ''
                if not company and employer and (
                    preceding.endswith(('.', '!', ':'))
                    or re.search(r'(?i)\b(?:progression|same employer|promotion)\b', preceding)
                ):
                    company = employer
            if not role or not company or not start_date or not _plausible_employer_line(company):
                continue
            role = re.sub(
                r'(?i)\s*\((?:contract|contractor|full[ -]?time|part[ -]?time|internship)\)$',
                '', role,
            ).strip()
            employer = company
            description = []
            for following_index in range(description_start, len(section)):
                following = section[following_index]
                if following_index in header_starts or DATE_RANGE_PATTERN.search(following):
                    break
                if re.match(r"(?i)^.+?\s+(?:at|@)\s+.+$", following) and _concise_role(following):
                    break
                description.append(following.strip(" |•-–—"))
            # Some documents put the role and its work details on the same undated line.
            if description_start == index + 2:
                role_line = section[index + 1].split("|", 1)[0].strip()
                remainder = "" if _layout_header_role(role_line) else role_line[len(role) :].strip(
                    " |•-–—."
                )
                if remainder:
                    description.insert(0, remainder)
            evidence_lines = [line]
            if previous_header[0] and role == previous_header[0]:
                evidence_lines.insert(0, section[index - 1])
            if not prefix:
                evidence_lines = section[max(0, index - 2) : index + 1]
            if section[index] != original_section[index]:
                evidence_lines = list(original_section[index:index + 2])
            if description_start == index + 2 and section[index + 1] not in evidence_lines:
                evidence_lines.append(section[index + 1])
            evidence_lines.extend(description)
            employment_type, role_location = _employment_details(
                " | ".join(evidence_lines[:2]), role
            )
            experiences.append(
                {
                    "role": role,
                    "company": company[:180],
                    "start_date": start_date,
                    "end_date": end_date,
                    "is_current": bool(OPEN_END_RE.fullmatch(match.group("end").strip())),
                    "date_label": match.group(0),
                    "employment_type": employment_type,
                    "location": role_location,
                    "description": " ".join(description)[:1000],
                    "source_evidence": "\n".join(evidence_lines)[:2000],
                    "confidence_status": "supported",
                }
            )
    return experiences


def _unheaded_employment_lines(lines):
    """Find an explicit dated-role block when a resume has no history heading.

    These observations can add supported roles, but never prove that the whole
    career history was enumerated for archival.
    """
    start = 0
    for index, line in enumerate(lines[:12]):
        if re.match(r'(?i)^(?:name|title|summary|skills|location|email|phone)\s*:', line):
            start = index + 1
    end = len(lines)
    for index in range(start, len(lines)):
        heading, _ = _heading_and_tail(lines[index])
        if heading in {
            'projects', 'education', 'certifications', 'publications talks  recognition'
        }:
            end = index
            break
    return lines[start:end]


def _plausible_institution_name(value):
    """A short, capitalized, digit-free line that could be a named institute

    (e.g. "IIT Bombay", "BITS Pilani") even without the word university/
    college/institute/school/academy. Only trusted right after a degree line.
    """
    words = value.split()
    return bool(
        1 <= len(words) <= 6 and len(value) <= 80
        and not re.search(r"\d", value)
        and all(word[:1].isupper() for word in words if word[:1].isalpha())
        and not _looks_like_role(value)
    )


def _education_rows(text, lines):
    rows = [value.strip() for value in re.findall(r"(?im)^\s*Education\s*:\s*(.+)$", text)]
    degree_words = re.compile(
        r"(?i)\b(b\.?tech|bachelor|master|mba|m\.?tech|degree|diploma|ph\.?d|"
        r"b\.?sc|m\.?sc|b\.?a|m\.?a|b\.?e|m\.?e|b\.?com|m\.?com|b\.?ca|m\.?ca|"
        r"b\.?ba|pgdm|postgraduate|undergraduate)\b"
    )
    institution_words = re.compile(r"(?i)\b(university|college|institute|school|academy)\b")
    for raw_value in _section_lines(lines, EDUCATION_HEADINGS):
        value = raw_value.strip(" |•-–—")
        if not value or len(value) > 240:
            continue
        if rows and value.casefold() == rows[-1].casefold():
            continue
        if rows and DATE_RANGE_PATTERN.fullmatch(value):
            rows[-1] = f"{rows[-1]} · {value}"
        elif rows and (
            (degree_words.search(rows[-1]) and (
                institution_words.search(value) or _plausible_institution_name(value)
            ))
            or ((institution_words.search(rows[-1]) or re.match(
                r"(?i)^(?:IIT|NIT|IIIT|BITS|IIM)\b", rows[-1]
            )) and degree_words.search(value))
        ):
            rows[-1] = f"{rows[-1]} · {value}"
        elif value not in rows:
            rows.append(value)
    return list(dict.fromkeys(rows))[:8]


PIPE_EXPERIENCE_PATTERN = re.compile(
    r"^\s*(?:Experience|Work)\s*:\s*([^|\n]+)\|([^|\n]+)\|"
    r"(\d{4}-\d{2}-\d{2})\|([^|\n]+)(?:\|([^\n]+))?$",
    re.IGNORECASE | re.MULTILINE,
)


def _parse_resume_legacy(file_obj, filename):
    text = extract_text(file_obj, filename)
    evidence_views = []
    layout = {}
    layout_regions = []
    if Path(filename).suffix.lower() == '.pdf':
        from .document_evidence import pdf_views

        # Keep independently extracted views separate for evidence validation.
        # The readable view is the model/parser input, never a concatenation.
        alternative = '' if OCR_REQUIRED_MARKER in text or OCR_USED_MARKER in text else (
            _poppler_pdf_text(file_obj))
        structure = (settings.configured
                     and getattr(settings, 'RESUME_LAYOUT_MODE', 'disabled') != 'disabled')
        evidence_views, layout = pdf_views(file_obj, text, alternative, include_structure=structure)
        readable = [view for view in evidence_views
                    if view['text'].strip() and view.get('parser_input', True)]
        if readable:
            selected = max(readable, key=lambda view: (
                _dated_role_count(view['text']),
                _pdf_readability(view['text'])[1],
                _pdf_readability(view['text'])[0],
            ))
            text = selected['text']
            layout['selected_method'] = selected['method']
            if selected['method'] == 'pdfplumber':
                line_number = 1
                for block in selected['blocks'][:80]:
                    layout_regions.append({
                        'page': block['page'], 'column': block['column'],
                        'line': line_number, 'bbox': block['bbox'],
                    })
                    line_number += len(block['text'].splitlines())
            counts = [_dated_role_count(view['text']) for view in readable]
            layout['independent_role_count_agreement'] = (
                max(counts) > 0 and counts.count(max(counts)) >= 2
            )
    elif Path(filename).suffix.lower() == '.docx':
        from .document_evidence import docx_view

        evidence_views, layout = docx_view(text)
    if Path(filename).suffix.lower() == ".pdf":
        file_obj.seek(0)
        for page in PdfReader(file_obj).pages:
            for reference in page.get("/Annots", []):
                annotation = reference.get_object()
                if not hasattr(annotation, "get"):
                    continue
                action = annotation.get("/A")
                if hasattr(action, "get_object"):
                    action = action.get_object()
                if hasattr(action, "get") and action.get("/S") == "/URI":
                    uri = str(action.get("/URI", ""))
                    if any(_profile_url(uri, host) for host in ("linkedin.com", "github.com")):
                        text += "\n" + uri
    # Some CV templates print the end date beside the role and the start date
    # beside its first bullet. Restore a single chronological date range.
    text = re.sub(
        r"(?m)^([^\S\n]*)(\d{2}/\d{4})[ \t]+([^\n]+)\n"
        r"[ \t]*(\d{2}/\d{4})[ \t]*(.*)$",
        lambda m: (
            "Experience: " + "|".join(m[3].rsplit(",", 2)[:2]) + "|"
            + "-".join(reversed(m[4].split("/"))) + "-01|"
            + "-".join(reversed(m[2].split("/"))) + f"-01\n{m[5]}"
        ),
        text,
    )
    return _parse_resume_text(text, filename, evidence_views, layout, layout_regions)


def parse_resume(file_obj, filename):
    """Keep the public parser contract; layout routing is opt-in and local only."""
    from .resume_text_safety import database_safe_extraction

    baseline = database_safe_extraction(_parse_resume_legacy(file_obj, filename))
    mode = (getattr(settings, 'RESUME_LAYOUT_MODE', 'disabled')
            if settings.configured else 'disabled')
    if mode == 'disabled':
        return baseline
    from .resume_layout import classify_layout, extract_document, parse_document

    document = extract_document(file_obj, filename, baseline=baseline)
    profile = classify_layout(document)
    routed = parse_document(document, profile)
    if mode == 'shadow':
        # Compare counts and decisions only. Never change facts or worker evidence.
        baseline['_layout_routing'] = {**routed['_layout_routing'], 'mode': 'shadow'}
        return baseline
    routed['_layout_routing']['mode'] = 'enabled'
    return database_safe_extraction(routed)


def _parse_resume_text(text, filename, evidence_views, layout, layout_regions):
    """Shared field extraction for legacy and layout-specific reading strategies."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    email_match = re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text)
    phone_match = re.search(r"(?:\+?91[-\s]?)?[6-9]\d{9}", text)
    linkedin = _profile_url(text, "linkedin.com")
    github = _profile_url(text, "github.com")
    # A tenure or a metric in a job description is not total career experience.
    years_match = re.search(
        r"(?i)(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s+(?:of\s+)?experience", text
    )
    if not years_match:
        years_match = re.search(
            r"(?im)^\s*(?:work|professional|total)\s+experience\s*[:|–-]?\s*"
            r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\b", text
        )
    skills_line = _value_after_label(text, "Skills")
    skills = [skill for skill in RESUME_SKILLS if re.search(rf"(?i)\b{re.escape(skill)}\b", text)]
    if skills_line:
        skills = list(
            dict.fromkeys([s.strip() for s in skills_line.split(",") if s.strip()] + skills)
        )
    # A "Skills"/"Technical Skills" heading followed by bulleted or wrapped
    # lines (the common real-world layout) isn't captured by the single-line
    # label above. Read the whole section body, bounded by the next heading.
    skills_section = _section_lines(lines, {"skills", "technical skills"})
    if skills_section:
        for index, line in enumerate(skills_section):
            if re.match(
                r"(?i)^(?:linkedin|github|phone|e-?mail|location|notice period|salary)\s*:",
                line,
            ):
                skills_section = skills_section[:index]
                break
        section_entries = [
            entry.strip(" \t•-–—*")
            for entry in re.split(
                r"[,;|\n]+(?![^()]*\))",
                ", ".join(re.sub(r"^[\w ,/&+–-]{1,60}:\s*", "", line)
                          for line in skills_section),
            )
        ]
        skills = list(dict.fromkeys(
            skills + [entry for entry in section_entries if 1 <= len(entry) <= 40]
        ))
    header_location = re.search(
        r"(?im)(?:^|\|)\s*Location\s*:\s*([^|\n]+)", "\n".join(lines[:5])
    )
    location = _value_after_label(text, "Location") or (
        header_location[1].strip() if header_location else ""
    ) or next(
        (city for line in lines[:5] for city in LOCATIONS if re.search(rf"(?i)\b{city}\b", line)),
        "",
    )
    name, name_source = _header_name(lines)
    headline = _concise_role(_value_after_label(text, "Role") or _value_after_label(text, "Title"))
    company = _value_after_label(text, "Company")
    experience_rows = []
    for match in PIPE_EXPERIENCE_PATTERN.finditer(text):
        end_value = match.group(4).strip()
        experience_rows.append(
            {
                "role": match.group(1).strip()[:180],
                "company": match.group(2).strip()[:180],
                "start_date": match.group(3),
                "end_date": None if OPEN_END_RE.fullmatch(end_value.strip()) else end_value,
                "is_current": bool(OPEN_END_RE.fullmatch(end_value.strip())),
                "date_label": f"{match.group(3)} — {end_value}",
                "employment_type": "",
                "location": "",
                "description": (match.group(5) or "").strip(),
                "source_evidence": match.group(0)[:2000],
                "confidence_status": "supported",
            }
        )
    section = _section_lines(lines, EXPERIENCE_HEADINGS)
    employment_lines = section or _unheaded_employment_lines(lines)
    # A tenure or a metric inside a job description/bullet is not the candidate's
    # total career experience. Only an explicit self-declared total outside the
    # employment section itself (summary, header) can override the computed total.
    excluded_lines = set(employment_lines)
    years_search_text = "\n".join(line for line in lines if line not in excluded_lines)
    years_match = re.search(
        r"(?i)(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s+(?:of\s+)?experience", years_search_text
    )
    if not years_match:
        years_match = re.search(
            r"(?im)^\s*(?:work|professional|total)\s+experience\s*[:|–-]?\s*"
            r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\b", years_search_text
        )
    for item in _standard_experiences(lines, employment_lines):
        key = (item["role"].lower(), item["company"].lower(), item["start_date"])
        existing = {
            (row["role"].lower(), row["company"].lower(), row["start_date"])
            for row in experience_rows
        }
        if key not in existing:
            experience_rows.append(item)
    unknown_start = re.compile(
        rf'(?i)^(?P<title>[^|]+)\|\s*start date (?:not stated|unknown|unavailable)'
        rf'\s*[-–—]\s*(?P<end>{DATE_VALUE_PATTERN})\s*$'
    )
    for index, line in enumerate(employment_lines):
        match = unknown_start.fullmatch(line)
        if not match or index == 0 or not _plausible_employer_line(employment_lines[index - 1]):
            continue
        role = _concise_role(match.group('title'))
        end = _resume_date(match.group('end'))
        if role and end:
            experience_rows.append({
                'role': role, 'company': employment_lines[index - 1].strip(),
                'start_date': None, 'end_date': end, 'is_current': False,
                'date_label': f'Start date not stated — {match.group("end")}',
                'employment_type': '', 'location': '', 'description': '',
                'source_evidence': '\n'.join(employment_lines[index - 1:index + 1])[:2000],
                'confidence_status': 'partial',
            })
    # Preserve explicitly paired undated history without making up employment dates.
    for line in _section_lines(lines, EXPERIENCE_HEADINGS):
        if DATE_RANGE_PATTERN.search(line):
            continue
        match = re.fullmatch(r"(.+?)\s+(?:at|@)\s+(.+)", line, re.IGNORECASE)
        if match and _looks_like_role(match.group(1)):
            role, employer = match.groups()
            if not any(
                row["role"] == role and row["company"] == employer for row in experience_rows
            ):
                experience_rows.append(
                    {
                        "role": role[:180],
                        "company": employer[:180],
                        "start_date": None,
                        "end_date": None,
                        "is_current": False,
                        "date_label": "Dates not specified",
                        "employment_type": _employment_details(line)[0],
                        "location": _employment_details(line)[1],
                        "description": "",
                        "source_evidence": line[:2000],
                        "confidence_status": "partial",
                    }
                )
    education_rows = _education_rows(text, lines)
    if experience_rows and (not headline or not company):
        current = max(experience_rows, key=lambda item: item["start_date"] or "")
        headline = headline or current["role"]
        company = company or current["company"]
    from .resume_understanding import total_experience as dated_experience

    total_experience = (
        float(years_match.group(1)) if years_match else dated_experience(experience_rows)
    )
    summary = _value_after_label(text, "Summary") or " ".join(
        _section_lines(lines, {"summary", "professional summary", "summary statement"})
    )[:2000]
    standout = _value_after_label(text, "Achievement")
    if not standout:
        # Select an intact evidence sentence, not an invented summary or a cut-off line.
        evidence_lines = _section_lines(lines, {"profile highlights"}) + _section_lines(
            lines, EXPERIENCE_HEADINGS
        )
        for index, line in enumerate(evidence_lines):
            candidate = line.lstrip(" •●▪-*\t")
            # PDF bullets often wrap across lines. Join bounded continuations,
            # stopping at another bullet, dated role, or completed sentence.
            for continuation in evidence_lines[index + 1:index + 6]:
                if (re.search(r"[.!?](?:\s|$)", candidate) or len(candidate) > 300
                        or re.match(r"^[•●▪*]", continuation)
                        or DATE_RANGE_PATTERN.search(continuation)):
                    break
                candidate += " " + continuation.strip()
            sentence = re.split(r"(?<=[.!?])\s+", candidate)[0]
            if (
                40 <= len(sentence) <= 300
                and sentence.endswith((".", "!"))
                and re.match(
                    r"(?i)^(built|shipped|delivered|launched|improved|reduced|"
                    r"architected|developed|optimized|spearheaded|\d+\s*→)",
                    sentence,
                )
            ):
                if not standout or re.search(r"\d", sentence):
                    standout = sentence
                if re.search(r"\d", sentence):
                    break
    notice_match = re.search(r"(?im)^\s*Notice(?: period)?\s*:\s*(\d+)\s*days?", text)
    current_salary = re.search(r"(?im)^\s*Current (?:salary|CTC)\s*:\s*(\d+(?:\.\d+)?)", text)
    expected_salary = re.search(r"(?im)^\s*Expected (?:salary|CTC)\s*:\s*(\d+(?:\.\d+)?)", text)
    work_preferences = []
    preference_patterns = [
        ("Flexible", r"\bflexible\b"),
        ("Remote", r"\bremote\b"),
        ("Hybrid", r"\bhybrid\b"),
        ("On-site", r"\b(?:on[ -]?site|office-based)\b"),
    ]
    for preference, pattern in preference_patterns:
        preference_text = (
            _value_after_label(text, "Work preferences")
            or _value_after_label(text, "Preferred work setup")
        )
        if re.search(pattern, preference_text, re.IGNORECASE):
            work_preferences.append(preference)
    normalized_headings = {_heading(line) for line in lines}
    explicit_no_employment = bool(
        re.search(
            r"(?i)\b(?:fresher|no (?:professional |work |employment )?experience|"
            r"seeking (?:a )?first (?:job|role)|never (?:been )?employed)\b",
            text,
        )
    )
    section = _section_lines(lines, EXPERIENCE_HEADINGS)
    employment_headings = sum(
        _heading_and_tail(line)[0] in EXPERIENCE_HEADINGS for line in lines
    )
    selective_headings = {
        'selected experience', 'relevant experience',
        'internship experience', 'internships',
    }
    selective_section = any(
        _heading_and_tail(line)[0] in selective_headings for line in lines
    )
    # Archiving needs an independently enumerable, bounded work-history section.
    # A successful model response or the parser's ordinary reliability heuristic
    # cannot prove that a free-form section contains every role.
    pipe_complete = bool(
        employment_headings == 1 and not selective_section
        and section
        and len(section) == len(experience_rows)
        and len(list(PIPE_EXPERIENCE_PATTERN.finditer(text))) == len(experience_rows)
        and all(PIPE_EXPERIENCE_PATTERN.fullmatch(line) for line in section)
        and all(row.get("start_date") and (row.get("end_date") or row.get("is_current"))
                for row in experience_rows)
        and not explicit_no_employment
        and len(text) <= RESUME_RAW_TEXT_LIMIT
    )
    # Standard dated layouts can also be counted independently. Every dated
    # header must map to one parsed row, and every line in the bounded section
    # must be covered by that row's verbatim evidence. Unpaired headers, umbrella
    # tenures, truncated evidence, and ambiguous undated lines fail closed.
    dated_lines = [line for line in section if DATE_RANGE_PATTERN.search(_table_date_range(line))]
    evidence = [row.get('source_evidence', '') for row in experience_rows]
    standard_complete = bool(
        employment_headings == 1 and section and not pipe_complete and not selective_section
        and len(dated_lines) == len(experience_rows) > 0
        and all(len(DATE_RANGE_PATTERN.findall(_table_date_range(line))) == 1
                for line in dated_lines)
        and all(row.get('start_date') and (row.get('end_date') or row.get('is_current'))
                for row in experience_rows)
        and all(sum(line in item for item in evidence) == 1 for line in dated_lines)
        and all(any(line.strip(' |•-–—') in item for item in evidence) for line in section)
        and all(
            line in dated_lines
            or line.lstrip().startswith(('-', '•', '*'))
            or line.rstrip().endswith(('.', '!', '?'))
            or any(line.strip(' |•-–—').casefold() in {
                row['company'].casefold(), row['role'].casefold()
            } or _layout_header_role(line) == row['role'] for row in experience_rows)
            for line in section
        )
        and all(not _looks_like_role(line) or any(
            (_layout_header_role(line) or _concise_role(line)) == row.get('role')
            for row in experience_rows
        ) for line in section if line not in dated_lines)
        and not explicit_no_employment and len(text) <= RESUME_RAW_TEXT_LIMIT
    )
    complete_for_archival = ((pipe_complete or standard_complete)
                             and OCR_REQUIRED_MARKER not in text and OCR_USED_MARKER not in text
                             and not layout.get('layout_incomplete')
                             and not layout.get('layout_uncertain')
                             and (Path(filename).suffix.lower() != '.pdf'
                                  or layout.get('independent_role_count_agreement', False)))
    return {
        "full_name": name[:180],
        "_identity_name_source": name_source,
        "headline": headline[:240],
        "current_company": company[:180],
        "email": email_match.group(0) if email_match else "",
        "phone": phone_match.group(0) if phone_match else "",
        "location": location,
        "total_experience": total_experience,
        "linkedin_url": linkedin,
        "github_url": github,
        "work_preferences": work_preferences,
        "skills": skills,
        "education": education_rows,
        "work_experiences": experience_rows,
        "_employment_parse": {
            "reliable": bool(experience_rows) and (
                sum(
                    len(DATE_RANGE_PATTERN.findall(_table_date_range(line)))
                    for line in _section_lines(lines, EXPERIENCE_HEADINGS)
                )
                <= sum(bool(row.get("start_date")) for row in experience_rows)
                + len({row["company"].casefold() for row in experience_rows})
            ),
            "recognized_roles": len(experience_rows),
            "section_detected": bool(normalized_headings & EXPERIENCE_HEADINGS),
            "explicit_no_employment": explicit_no_employment,
            "complete_for_archival": complete_for_archival,
            "ocr_required": OCR_REQUIRED_MARKER in text,
            "ocr_used": OCR_USED_MARKER in text,
            "rule_role_keys": [
                {key: row.get(key) for key in (
                    "company", "role", "start_date", "end_date", "is_current", "date_label"
                )}
                for row in experience_rows
            ] if complete_for_archival else [],
        },
        "notice_period_days": int(notice_match.group(1)) if notice_match else None,
        "current_salary_lpa": float(current_salary.group(1)) if current_salary else None,
        "expected_salary_lpa": float(expected_salary.group(1)) if expected_salary else None,
        "summary": summary,
        "raw_text": text[:RESUME_RAW_TEXT_LIMIT],
        "_text_truncated": len(text) > RESUME_RAW_TEXT_LIMIT,
        "_document_layout": layout,
        # Worker-only, removed before persistence. No extra raw document copies in DB.
        "_evidence_views": evidence_views,
        "_layout_regions": layout_regions,
        "standout_signal": standout[:1000],
    }


def _search_role(query):
    role_match = re.search(
        r"(?i)\b(backend engineer|frontend engineer|full.?stack (?:engineer|developer)|"
        r"software engineer|platform engineer|data engineer|product manager|designer|engineer)\b",
        query,
    )
    if role_match:
        start = role_match.start()
        prefix = query[:start].strip()
        if (
            prefix
            and len(prefix.split()) <= 3
            and re.search(r"(?i)\b(ai|ml|genai|senior|staff|lead|founding)\b", prefix)
        ):
            return f"{prefix} {role_match.group(1)}".strip()
        return role_match.group(1)
    candidate = re.split(
        r"(?i)\b(?:with|having)\b|\b\d+(?:\.\d+)?\s*(?:\+?\s*years?|yrs?)\b|"
        r"\b(?:remote|hybrid|on[ -]?site|in\s+[A-Z][\w-]+)\b",
        query,
        maxsplit=1,
    )[0]
    candidate = re.sub(
        r"(?i)^\s*(?:find|show me|looking for|search for|we need|hire|hiring)\s+", "", candidate
    ).strip(" ,.-")
    if candidate and len(candidate.split()) <= 8 and _looks_like_role(candidate):
        return candidate
    return ""


def _display_role(value):
    if not value:
        return ""
    normalized = value.title()
    return re.sub(r"\b(?:Ai|Ml|Genai)\b", lambda match: match.group(0).upper(), normalized)


def parse_search_query(query):
    lower = query.lower()
    years = re.search(r"(\d+(?:\.\d+)?)\s*(?:\+?\s*years?|yrs?)", lower)
    years_range = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:to|-|–)\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?)", lower
    )
    location = next((city for city in LOCATIONS if city.lower() in lower), None)
    skills = [skill for skill in KNOWN_SKILLS if skill.lower() in lower]
    role = _search_role(query)
    remote = "remote" in lower or "work from home" in lower
    work_preferences = []
    for label, pattern in (
        ("Remote", r"\bremote\b|work from home"),
        ("Hybrid", r"\bhybrid\b"),
        ("On-site", r"\b(?:on[ -]?site|office-based)\b"),
        ("Flexible", r"\bflexible\b"),
    ):
        if re.search(pattern, lower):
            work_preferences.append(label)
    employment_type = next(
        (
            label
            for label, pattern in (
                ("Contract", r"\bcontract(?:or)?\b"),
                ("Part-time", r"\bpart[ -]?time\b"),
                ("Full-time", r"\bfull[ -]?time\b"),
            )
            if re.search(pattern, lower)
        ),
        "",
    )
    criteria = {
        "role": _display_role(role),
        "skills": skills,
        "min_experience": float(years_range.group(1))
        if years_range
        else (float(years.group(1)) if years else None),
        "max_experience": float(years_range.group(2)) if years_range else None,
        "location": location,
        "remote_ok": remote,
        "notice_period_days": None,
        "max_salary_lpa": None,
        "employment_type": employment_type,
        "work_preferences": work_preferences,
    }
    notice = re.search(r"(?:within|under|up to)\s*(\d+)\s*days?", lower)
    if notice:
        criteria["notice_period_days"] = int(notice.group(1))
    salary = re.search(r"(?:under|up to|max(?:imum)?)\s*(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?)", lower)
    if salary:
        criteria["max_salary_lpa"] = float(salary.group(1))
    question = next_search_question(criteria)
    return criteria, question


def apply_search_answer(criteria, answer):
    lower = answer.lower()
    city = next((city for city in LOCATIONS if city.lower() in lower), None)
    if "remote" in lower or "anywhere" in lower:
        criteria["remote_ok"] = True
    if city and city != "Remote":
        criteria["location"] = city
    if not criteria.get("role"):
        criteria["role"] = _display_role(_search_role(answer))
    for skill in KNOWN_SKILLS:
        if skill.lower() in lower and skill not in criteria.get("skills", []):
            criteria.setdefault("skills", []).append(skill)
    return criteria


def next_search_question(criteria):
    if not criteria.get("role"):
        return "Which role or job title should these candidates match?"
    if not criteria.get("location") and not criteria.get("remote_ok"):
        return "Do you have a preferred location, or are remote candidates acceptable?"
    return ""


def calculate_match(candidate, criteria):
    score = Decimal("55")
    reasons = []
    role = criteria.get("role", "").replace(" Engineer", "").lower()
    if role and role in candidate.headline.lower():
        score += 15
        reasons.append(f"Current role aligns with {criteria['role']}")
    requested_skills = criteria.get("skills") or []
    candidate_skills = {skill.lower() for skill in candidate.skills}
    matched = [skill for skill in requested_skills if skill.lower() in candidate_skills]
    if requested_skills:
        score += Decimal(str(20 * len(matched) / len(requested_skills)))
    if matched:
        reasons.append(f"Matches {', '.join(matched)}")
    minimum = criteria.get("min_experience")
    maximum = criteria.get("max_experience")
    known_experience = candidate.known_total_experience
    if known_experience is None and (minimum is not None or maximum is not None):
        reasons.append("Total experience: Not Established")
    if (minimum is not None and known_experience is not None
            and float(known_experience) >= float(minimum)):
        score += 7
        reasons.append("Experience meets the requested level")
    if (maximum is not None and known_experience is not None
            and float(known_experience) > float(maximum)):
        score -= 8
    location = criteria.get("location")
    if location and candidate.location.lower() == location.lower():
        score += 8
        reasons.append(f"Based in {candidate.location}")
    elif criteria.get("remote_ok") and candidate.location.lower() == "remote":
        score += 8
        reasons.append("Available remotely")
    return max(0, min(99, int(score))), reasons or ["Relevant adjacent experience"]


def years_between(start, end=None):
    end = end or date.today()
    return round((end - start).days / 365.25, 1)


def parse_date(value):
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()
