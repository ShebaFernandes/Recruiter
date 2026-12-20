"""Read-only hashes of existing applications and candidate ownership; no private content output."""
import hashlib,json,os
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from django.core.serializers.json import DjangoJSONEncoder
from talent.models import CandidateProfile,CareerApplication,OpportunityApplication,OpportunityPosting,OpportunityPublicationEvent
result={}
for model in [CareerApplication,OpportunityApplication,OpportunityPosting,OpportunityPublicationEvent]:
 result[model.__name__]={str(row['id']):hashlib.sha256(json.dumps(row,sort_keys=True,cls=DjangoJSONEncoder).encode()).hexdigest() for row in model.objects.order_by('pk').values().iterator()}
result['candidate_ownership']={str(pk):user_id for pk,user_id in CandidateProfile.objects.order_by('pk').values_list('pk','user_id')}
print(json.dumps(result,sort_keys=True))
