"""Read-only production acceptance. Never submits an invitation or writes a session."""
import os,json,hashlib
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from unittest.mock import patch
from django.contrib import admin
from django.test import RequestFactory
from django.core.serializers.json import DjangoJSONEncoder
from talent.models import CandidateProfile,UserRole,StaffMembership,AccountActionToken
from talent.staff_team import AddMemberForm
from django.contrib.auth.models import User
emails=['dikshita','joel','bhanusree','jaison','pavithra.s','pranav','sivaprasad']
owner=User.objects.filter(is_superuser=True,is_active=True).order_by('pk').first()
assert owner
result={}
with patch('django.core.mail.message.EmailMessage.send',side_effect=AssertionError('Emails prohibited during acceptance')):
 for local in emails:
  email=local+'@enterrecruitment.com'
  user=User.objects.get(email__iexact=email)
  values={
   'identity':User.objects.filter(pk=user.pk).values('id','username','email','password','first_name','last_name','date_joined','is_staff','is_active','is_superuser').get(),
   'profiles':list(CandidateProfile.objects.filter(user=user).values()),
   'roles':list(UserRole.objects.filter(user=user).values()),
   'membership':list(StaffMembership.objects.filter(user=user).values()),
   'groups':list(user.groups.order_by('pk').values_list('pk',flat=True)),
   'permissions':list(user.user_permissions.order_by('pk').values_list('pk',flat=True)),
   'tokens':list(AccountActionToken.objects.filter(user=user).order_by('pk').values()),
  }
  result[str(user.pk)]=hashlib.sha256(json.dumps(values,sort_keys=True,cls=DjangoJSONEncoder).encode()).hexdigest()
  if os.environ.get('VERIFY_MANUAL_INVITATION')=='1':
   form=AddMemberForm({'full_name':'Read only validation','email':email,'role':'member'},actor=owner)
   assert form.is_valid(),(local,form.errors.as_json())
 if os.environ.get('VERIFY_MANUAL_INVITATION')=='1':
  req=RequestFactory().get('/admin/team/?action=add',secure=True,HTTP_HOST='enter.careers')
  req.user=owner;req.session={};req.current_app=admin.site.name
  from django.contrib.messages.storage.fallback import FallbackStorage
  req._messages=FallbackStorage(req)
  from django.urls import resolve
  response=resolve('/admin/team/').func(req)
  response.render()
  assert response.status_code==200
  assert b'Saving sends an invitation' in response.content
  assert b'Existing candidate profiles and passwords are kept' in response.content
print(json.dumps({'protected_accounts':result,'emails_sent':0,'invitation_submissions':0,'manual_form_verified':os.environ.get('VERIFY_MANUAL_INVITATION')=='1'},sort_keys=True))
