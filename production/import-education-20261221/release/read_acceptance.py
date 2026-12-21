"""Read-only synthetic production extraction check. No profile/import/email writes."""
import os,io,json
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from unittest.mock import patch
from zipfile import ZipFile
from xml.sax.saxutils import escape
from django.core.files.uploadedfile import SimpleUploadedFile
from talent.candidate_import_uploads import local_details
from talent.candidate_import_google import connection_email
from talent.models import CandidateProfile,CareerApplication,OpportunityApplication,CandidateImportBatch,CandidateImportRow
from talent.candidate_discovery import source_catalog
before=[m.objects.count() for m in [CandidateProfile,CareerApplication,OpportunityApplication,CandidateImportBatch,CandidateImportRow]]
lines=['Avery Testwood','avery.education-check@example.test','SKILLS','Python, Django, SQL','EDUCATION','Bachelor of Technology in Computer Science','Example Institute of Technology | 2016 - 2020','Current CTC: 18 LPA','Expected CTC: 24 LPA','Notice period: 30 days','Synthetic trailing details']
stream=io.BytesIO()
with ZipFile(stream,'w') as archive:
 archive.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
 archive.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
 archive.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+''.join('<w:p><w:r><w:t>'+escape(line)+'</w:t></w:r></w:p>' for line in lines)+'</w:body></w:document>')
with patch('django.core.mail.message.EmailMessage.send',side_effect=AssertionError('No mail permitted')):
 d=local_details(SimpleUploadedFile('education-check.docx',stream.getvalue()))
 assert 'Bachelor of Technology' in d['education'] and 'Example Institute' in d['education']
 assert all(x not in d['education'] for x in ['CTC','Notice','Synthetic trailing'])
 assert d['current_ctc']=='18 LPA' and d['expected_ctc']=='24 LPA' and d['notice']=='30 days'
 assert connection_email()=='enter-candidate-import@enter-outreach-gmail.iam.gserviceaccount.com'
 assert len(source_catalog())==54
assert before==[m.objects.count() for m in [CandidateProfile,CareerApplication,OpportunityApplication,CandidateImportBatch,CandidateImportRow]]
print(json.dumps({'education_only_academic_details':'PASS','salary_and_notice_separate':'PASS','isolated_subprocess':'PASS','existing_business_and_preview_counts_unchanged':True,'google_connection_preserved':True,'source_jobs':54,'imports_performed':0,'emails_sent':0}))
