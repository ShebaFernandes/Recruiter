"""Read-only production importer acceptance; no import POST or mail."""
import os,json
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from unittest.mock import patch
from django.contrib import admin
from django.contrib.auth.models import User,AnonymousUser
from django.test import RequestFactory
from django.urls import resolve
from talent.candidate_import import require_importer
from talent.candidate_import_google import GoogleReader,connection_email
from talent.candidate_discovery import source_catalog
from talent.models import CandidateImportBatch,CandidateImportRow
owner=User.objects.filter(is_superuser=True,is_staff=True,is_active=True).first();assert owner
with patch('django.core.mail.message.EmailMessage.send',side_effect=AssertionError('No email permitted')):
 r=RequestFactory().get('/admin/candidate-import/',secure=True,HTTP_HOST='enter.careers');r.user=owner;r.session={};r.current_app=admin.site.name
 response=resolve(r.path).func(r);response.render();assert response.status_code==200
 for phrase in [b'Upload resumes',b'Google Sheets',b'Load preview',b'Upload details']:assert phrase in response.content
 assert connection_email()=='enter-candidate-import@enter-outreach-gmail.iam.gserviceaccount.com'
 title,rows=GoogleReader().snapshot('1MnaTMiHR53XiPSnr_-OdIQgDgJqT29I9z8UGk-rgWzQ',524011698)
 assert title=='Hiring Drive' and len(rows)>1
 from django.core.exceptions import PermissionDenied
 try:require_importer(AnonymousUser())
 except PermissionDenied:pass
 else:raise AssertionError('Anonymous import allowed')
 assert len(source_catalog())==54
print(json.dumps({'importer_get':'PASS','google_sheet_read':'PASS','sheet_rows':len(rows)-1,'import_batches':CandidateImportBatch.objects.count(),'import_rows':CandidateImportRow.objects.count(),'original_jobs':54,'candidate_import_posts':0,'emails_sent':0}))
