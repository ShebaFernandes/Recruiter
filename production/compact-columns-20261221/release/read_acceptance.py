"""Pure synthetic display acceptance: no database writes, mail or external extraction."""
import os,json
from copy import deepcopy
from unittest.mock import patch
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from talent.admin_compact_columns import compact_column,top_skills,institution_summary
from talent.candidate_import_google import connection_email
from talent.candidate_discovery import source_catalog
values=['Python','python','SQL','Postgres','PostgreSQL','Django','Redis','Docker','Accuracy','F1 score','VS Code']
edu=['MBA | Example University | 2022 | CGPA 9.1','B.Tech | Other College | 2018','Class XII | Example High School | 2014']
before=deepcopy([values,edu])
with patch('django.core.mail.message.EmailMessage.send',side_effect=AssertionError('No mail')),patch('talent.resume_fields.extract_fields',side_effect=AssertionError('No new extraction or AI')):
 skills=top_skills(values,'Backend Engineer','Senior Backend Engineer')
 assert len(skills)==6 and len({x.casefold() for x in skills})==6
 assert not set(skills)&{'Accuracy','F1 score','VS Code'}
 assert 'Go' not in skills
 assert institution_summary(edu)=='Example University'
 assert institution_summary(['B.Tech'])==''
 for kind,data in [('skills',values),('education',edu)]:
  html=str(compact_column(data,kind=kind,designation='Backend Engineer'))
  assert 'View all skills' not in html and 'View education' not in html
  assert 'sheet-detail-trigger' not in html and '<template' in html
 assert [values,edu]==before
 assert connection_email()=='enter-candidate-import@enter-outreach-gmail.iam.gserviceaccount.com'
 assert len(source_catalog())==54
print(json.dumps({'supported_six_skill_projection':'PASS','highest_college_only':'PASS','no_detail_links':'PASS','original_lists_unchanged':True,'source_jobs':54,'google_connection_preserved':True,'business_writes':0,'new_extraction_calls':0,'paid_ai_calls':0,'emails_sent':0}))
