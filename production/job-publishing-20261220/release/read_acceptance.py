"""GET-only production editor/publication acceptance; never creates a job, session or email."""
import os,json
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from unittest.mock import patch
from django.contrib import admin
from django.contrib.auth.models import User,AnonymousUser
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory
from django.urls import resolve
from talent.job_publishing import preview_job,require_publisher
from talent.models import OpportunityPosting,OpportunityPublicationEvent
from talent.candidate_discovery import source_catalog,catalog
owner=User.objects.filter(is_superuser=True,is_staff=True,is_active=True).first()
assert owner
rf=RequestFactory()
with patch('django.core.mail.message.EmailMessage.send',side_effect=AssertionError('Email prohibited during deployment acceptance')):
 for path in ['/admin/jobs/','/admin/jobs/add/']:
  req=rf.get(path,secure=True,HTTP_HOST='enter.careers');req.user=owner;req.session={};req.current_app=admin.site.name;req._messages=FallbackStorage(req)
  response=resolve(path).func(req);response.render()
  assert response.status_code==200
  if path.endswith('add/'):
   for text in [b'job-select-arrow',b'Save draft',b'Save &amp; preview',b'Publish job',b'Interview expectations']:
    assert text in response.content,text
 for actor in [AnonymousUser(),User(pk=0,is_staff=True,is_active=True)]:
  try:require_publisher(actor)
  except PermissionDenied:pass
  else:raise AssertionError('Non-admin publisher access')
  req=rf.get('/api/v1/opportunities/preview/job-not-real-aaaaaaaaaaaa/');req.user=actor
  try:preview_job(req,'job-not-real-aaaaaaaaaaaa')
  except PermissionDenied:pass
  else:raise AssertionError('Private preview exposed')
 assert len(source_catalog())==54
print(json.dumps({'editor_get':'PASS','public_source_jobs':54,'managed_jobs':OpportunityPosting.objects.count(),'audit_events':OpportunityPublicationEvent.objects.count(),'public_catalog_count':len(catalog()),'member_and_anonymous_preview_denied':True,'job_posts':0,'emails_sent':0}))
