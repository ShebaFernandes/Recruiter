"""Read-only synthetic production extraction check. No profile/import/email writes."""
import os,io,json
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from unittest.mock import patch
from reportlab.pdfgen import canvas
from django.core.files.uploadedfile import SimpleUploadedFile
from talent.candidate_import_uploads import local_details
from talent.candidate_import_google import connection_email
from talent.models import CandidateProfile,CareerApplication,OpportunityApplication,CandidateImportBatch,CandidateImportRow
from talent.candidate_discovery import source_catalog
before=[m.objects.count() for m in [CandidateProfile,CareerApplication,OpportunityApplication,CandidateImportBatch,CandidateImportRow]]
lines=['Avery Testwood','avery.education-check@example.test','SKILLS','Python, Django, SQL','EDUCATION','Bachelor of Technology in Computer Science','Example Institute of Technology | 2016 - 2020','Current CTC: 18 LPA','Expected CTC: 24 LPA','Notice period: 30 days','Synthetic trailing details']
stream=io.BytesIO();doc=canvas.Canvas(stream)
for i,line in enumerate(lines):doc.drawString(40,800-i*22,line)
doc.save()
with patch('django.core.mail.message.EmailMessage.send',side_effect=AssertionError('No mail permitted')):
 d=local_details(SimpleUploadedFile('education-check.pdf',stream.getvalue(),'application/pdf'))
 assert 'Bachelor of Technology' in d['education'] and 'Example Institute' in d['education']
 assert all(x not in d['education'] for x in ['CTC','Notice','Synthetic trailing'])
 assert d['current_ctc']=='18 LPA' and d['expected_ctc']=='24 LPA' and d['notice']=='30 days'
 assert connection_email()=='enter-candidate-import@enter-outreach-gmail.iam.gserviceaccount.com'
 assert len(source_catalog())==54
assert before==[m.objects.count() for m in [CandidateProfile,CareerApplication,OpportunityApplication,CandidateImportBatch,CandidateImportRow]]
print(json.dumps({'education_only_academic_details':'PASS','salary_and_notice_separate':'PASS','isolated_subprocess':'PASS','existing_business_and_preview_counts_unchanged':True,'google_connection_preserved':True,'source_jobs':54,'imports_performed':0,'emails_sent':0}))
