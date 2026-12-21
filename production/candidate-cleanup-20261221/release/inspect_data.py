"""Private database-side fingerprints without loading resume JSON into the API process."""
import os,json
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from django.db import connection,transaction
from talent import models
from django.contrib.auth.models import User
result={}
with transaction.atomic():
 with connection.cursor() as c:
  c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
  for name in ['CandidateProfile','CareerApplication','OpportunityApplication','OpportunityPosting','OpportunityPublicationEvent','Resume','WorkExperience','StaffMembership','UserRole','CandidateImportBatch','CandidateImportRow','CandidateUpdateNotification','EnquiryNotification','User']:
   model=User if name=='User' else getattr(models,name)
   c.execute('SELECT id, md5(row_to_json(t)::text) FROM '+connection.ops.quote_name(model._meta.db_table)+' t ORDER BY id')
   result[name]={str(pk):value for pk,value in c}
 result['candidate_ownership']={str(pk):uid for pk,uid in models.CandidateProfile.objects.values_list('pk','user_id')}
print(json.dumps(result,sort_keys=True))
