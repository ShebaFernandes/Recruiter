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
synthetic={'supported_six_skill_projection':'PASS','highest_college_only':'PASS','no_detail_links':'PASS','original_lists_unchanged':True,'source_jobs':54,'google_connection_preserved':True,'business_writes':0,'new_extraction_calls':0,'paid_ai_calls':0,'emails_sent':0}

# Exercise the exact projections on every existing row without changing or
# downloading anything. Keep raw resume JSON bounded to one version at a time.
from django.db import connection,transaction
from talent.models import CandidateProfile,CareerApplication,OpportunityApplication,Resume
from talent.admin_resume_columns import resume_column_values
from talent.candidate_discovery import catalog

def safe_data(resume):
 if not resume or resume.scan_status!='clean' or resume.processing_status!='completed':return {}
 data=resume.extracted_data if isinstance(resume.extracted_data,dict) else {}
 return {} if data.get('_identity_issue') or data.get('_blocked_proposals') else data

counts={'candidate_rows_rendered':0,'career_application_rows_rendered':0}
with transaction.atomic(),patch('django.core.mail.message.EmailMessage.send',side_effect=AssertionError('No mail')),patch('talent.resume_fields.extract_fields',side_effect=AssertionError('No new extraction or AI')):
 with connection.cursor() as cursor:
  cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
 roles={row['id']:row for row in catalog()}
 latest=dict(OpportunityApplication.objects.order_by('candidate_id','-created_at','-pk').distinct('candidate_id').values_list('candidate_id','opportunity_id'))
 for profile in CandidateProfile.objects.only('id','skills','education','headline','current_company').order_by('pk').iterator(chunk_size=10):
  resume=Resume.objects.filter(candidate_id=profile.pk).only('id','candidate_id','scan_status','processing_status','extracted_data').order_by('-uploaded_at','-pk').first()
  data=safe_data(resume);supplement=resume_column_values(profile,resume)
  role=roles.get(latest.get(profile.pk),{})
  compact_column(profile.skills,kind='skills',designation=profile.headline or supplement.get('headline',''),applied_role=role.get('title',''),applied_skills=role.get('skills',[]))
  compact_column(profile.education or supplement.get('education',[]),kind='education',extracted=data)
  counts['candidate_rows_rendered']+=1
 for application in CareerApplication.objects.only('id','skills','education','headline','position').order_by('pk').iterator(chunk_size=10):
  resume=Resume.objects.filter(career_application_id=application.pk).only('id','career_application_id','scan_status','processing_status','extracted_data').order_by('-uploaded_at','-pk').first()
  compact_column(application.skills,kind='skills',designation=application.headline,applied_role=application.position)
  compact_column(application.education,kind='education',extracted=safe_data(resume))
  counts['career_application_rows_rendered']+=1
from pathlib import Path
js=Path('talent/static/admin/enter/spreadsheet.js').read_text()
assert 'function displayText(cell)' in js
assert js.count('valueBar.value=displayText(cell)')==2
reported=['Diploma in Computer Science — Maharaja Agrasen Himalayan Garhwal University, 2020–2023 · Full Stack Open — Modern Web Development, University of Helsinki · Python & Django Full Stack Bootcamp, Udemy.']
assert institution_summary(reported)=='Maharaja Agrasen Himalayan Garhwal University'
print(json.dumps({**synthetic,'existing_row_projection_check':'PASS',**counts,'selected_value_bar_uses_display_summary':True,'reported_diploma_college_only':'PASS'}))
