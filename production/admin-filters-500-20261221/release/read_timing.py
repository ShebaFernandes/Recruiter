"""Read-only server render timing for the real production Admin candidate list."""
import json
import os
import time

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()

from django.contrib import admin
from django.contrib.auth.models import User
from django.db import connection, transaction
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from talent.models import CandidateProfile

with transaction.atomic():
    with connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    owner = User.objects.filter(is_superuser=True, is_active=True).first()
    assert owner is not None
    request = RequestFactory().get(reverse("admin:talent_candidateprofile_changelist"))
    request.user = owner
    started = time.monotonic()
    with CaptureQueriesContext(connection) as queries:
        response = admin.site._registry[CandidateProfile].changelist_view(request)
        response.render()
        content = response.content
    elapsed = round(time.monotonic() - started, 3)
    changelist = response.context_data["cl"]
    count = len(changelist.result_list)
    assert response.status_code == 200 and count > 0
    assert b"enter-sheet-page" in content
    print(json.dumps({
        "status": 200,
        "server_render_seconds": elapsed,
        "sql_queries": len(queries),
        "result_count": changelist.result_count,
        "page_rows": count,
        "page_size": changelist.list_per_page,
        "html_bytes": len(content),
        "database_writes": 0,
    }))
