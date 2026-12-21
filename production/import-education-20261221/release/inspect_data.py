"""Read-only fingerprints; private rows are never printed in deployment logs."""
import hashlib,json,os
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from django.core.serializers.json import DjangoJSONEncoder
from django.contrib.auth.models import User
from talent import models
result={}
for name in ['CandidateProfile','CareerApplication','OpportunityApplication','OpportunityPosting','OpportunityPublicationEvent','Resume','TeamMembership','UserRole','CandidateImportBatch','CandidateImportRow']:
 model=getattr(models,name,None)
 if model is None:continue
 result[name]={str(row['id']):hashlib.sha256(json.dumps(row,sort_keys=True,cls=DjangoJSONEncoder).encode()).hexdigest() for row in model.objects.order_by('pk').values().iterator()}
result['User']={str(row['id']):hashlib.sha256(json.dumps(row,sort_keys=True,cls=DjangoJSONEncoder).encode()).hexdigest() for row in User.objects.order_by('pk').values().iterator()}
result['candidate_ownership']={str(pk):uid for pk,uid in models.CandidateProfile.objects.values_list('pk','user_id')}
print(json.dumps(result,sort_keys=True))
