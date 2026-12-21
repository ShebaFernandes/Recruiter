"""Read-only Google APIs. User URLs supply IDs only, never arbitrary request destinations."""

import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from google.auth.transport.requests import Request
from google.oauth2 import service_account

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
]
MAX_ROWS = 5000
MAX_COLUMNS = 60
ID = re.compile(r"[A-Za-z0-9_-]{10,200}\Z")


class ImportProblem(Exception):
    """Safe user-facing error; upstream responses and credentials are never displayed."""


def sheet_reference(url):
    parsed = urlsplit(url)
    match = re.fullmatch(r"/spreadsheets/d/([A-Za-z0-9_-]{10,200})(?:/.*)?", parsed.path)
    if parsed.scheme != "https" or parsed.netloc != "docs.google.com" or not match:
        raise ImportProblem("Paste a Google Sheets link starting with https://docs.google.com/.")
    query = parse_qs(parsed.query + "&" + parsed.fragment)
    try:
        gid = int(query.get("gid", ["0"])[0])
        if gid < 0:
            raise ValueError
    except ValueError as error:
        raise ImportProblem("The sheet tab ID is invalid.") from error
    return match[1], gid


def drive_reference(url):
    parsed = urlsplit(url.strip())
    if parsed.scheme != "https" or parsed.netloc not in {"drive.google.com", "docs.google.com"}:
        raise ImportProblem("Resume must be a Google Drive PDF or DOCX link.")
    match = re.fullmatch(r"/(?:file|document)/d/([A-Za-z0-9_-]{10,200})(?:/.*)?", parsed.path)
    file_id = match[1] if match else parse_qs(parsed.query).get("id", [""])[0]
    if not ID.fullmatch(file_id) or (not match and parsed.path not in {"/open", "/uc"}):
        raise ImportProblem("The resume Drive link is invalid or points to a folder.")
    return file_id


def connection_email():
    path = getattr(settings, "CANDIDATE_IMPORT_GOOGLE_CREDENTIALS", "")
    if not path:
        return ""
    try:
        data = json.loads(Path(path).read_text())
        return data.get("client_email", "") if data.get("type") == "service_account" else ""
    except (OSError, ValueError):
        return ""


class GoogleReader:
    def __init__(self):
        path = getattr(settings, "CANDIDATE_IMPORT_GOOGLE_CREDENTIALS", "")
        if not path:
            raise ImportProblem("The private Google import connection has not been configured yet.")
        try:
            self.credentials = service_account.Credentials.from_service_account_file(
                path,
                scopes=SCOPES,
            )
            transport = Request()

            def bounded_request(*args, **kwargs):
                kwargs["timeout"] = 20
                return transport(*args, **kwargs)

            self.credentials.refresh(bounded_request)
        except Exception as error:
            raise ImportProblem(
                "The Google import connection is unavailable. Contact support."
            ) from error

    def get(self, url, *, params=None, limit=8 * 1024 * 1024, binary=False):
        try:
            with httpx.stream(
                "GET",
                url,
                params=params,
                headers={"Authorization": f"Bearer {self.credentials.token}"},
                timeout=20,
                follow_redirects=False,
            ) as response:
                if response.status_code != 200:
                    raise ImportProblem(
                        "Google could not read this file. "
                        "Check Viewer access and download permissions."
                    )
                content = bytearray()
                for chunk in response.iter_bytes():
                    content.extend(chunk)
                    if len(content) > limit:
                        raise ImportProblem("This Google file is too large for an import batch.")
            return bytes(content) if binary else json.loads(content)
        except ImportProblem:
            raise
        except Exception as error:
            raise ImportProblem("Google could not be reached. Please try again.") from error

    def snapshot(self, spreadsheet_id, gid):
        url = f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}"
        meta = self.get(url, params={"fields": "sheets.properties"})
        tabs = [
            s["properties"] for s in meta.get("sheets", []) if s["properties"]["sheetId"] == gid
        ]
        if not tabs:
            raise ImportProblem("That tab was not found. Copy its link from Google Sheets.")
        tab = tabs[0]
        if tab.get("hidden"):
            raise ImportProblem("Select a visible sheet tab.")
        # A bounded snapshot; inspect one extra row/column and reject truncation.
        title = tab["title"]
        quoted = "'" + title.replace("'", "''") + "'"
        grid = self.get(
            url,
            params={
                "ranges": f"{quoted}!A1:BI{MAX_ROWS + 2}",
                "fields": "sheets(data(rowData(values(formattedValue,hyperlink,textFormatRuns))))",
            },
        )
        rows = []
        for sheet in grid.get("sheets", []):
            for data in sheet.get("data", []):
                rows.extend(data.get("rowData", []))
        result = []
        for row in rows:
            cells = row.get("values", [])
            if any(c.get("formattedValue") for c in cells[MAX_COLUMNS:]):
                raise ImportProblem("Limit each import tab to 60 populated columns.")
            values = [str(c.get("formattedValue", "")) for c in cells[:MAX_COLUMNS]]
            links = {}
            for index, cell in enumerate(cells[:MAX_COLUMNS]):
                urls = {cell.get("hyperlink", "")} | {
                    run.get("format", {}).get("link", {}).get("uri", "")
                    for run in cell.get("textFormatRuns", [])
                }
                urls.discard("")
                if len(urls) == 1:
                    links[str(index)] = urls.pop()
                elif len(urls) > 1:
                    links[str(index)] = "multiple links"
            result.append((values, links))
        while result and not any(result[-1][0]):
            result.pop()
        if len(result) > MAX_ROWS + 1:
            raise ImportProblem("Split this tab into batches of at most 5,000 candidates.")
        if len(result) < 2:
            raise ImportProblem("This tab needs a header row and at least one candidate.")
        return title, result

    def resume(self, url):
        file_id = drive_reference(url)
        endpoint = f"https://www.googleapis.com/drive/v3/files/{file_id}"
        meta = self.get(
            endpoint,
            params={
                "fields": "name,mimeType,size,capabilities,trashed",
                "supportsAllDrives": "true",
            },
        )
        types = {
            "application/pdf": ".pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
        }
        ext = types.get(meta.get("mimeType"))
        if not ext or meta.get("trashed") or not meta.get("capabilities", {}).get("canDownload"):
            raise ImportProblem(
                "Resume must be a downloadable PDF or DOCX, not a folder or Google Doc."
            )
        limit = settings.RESUME_MAX_BYTES
        if int(meta.get("size", limit + 1)) > limit:
            raise ImportProblem("Resume exceeds the platform's upload size limit.")
        content = self.get(
            endpoint, params={"alt": "media", "supportsAllDrives": "true"}, limit=limit, binary=True
        )
        if not content.startswith(b"%PDF-" if ext == ".pdf" else b"PK"):
            raise ImportProblem("Resume content does not match its PDF or DOCX format.")
        name = Path(meta.get("name", "resume")).name[:240]
        if not name.lower().endswith(ext):
            name += ext
        return SimpleUploadedFile(name, content, content_type=meta["mimeType"])
