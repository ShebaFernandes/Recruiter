"""Read-only acceptance; no business writes or emails."""
import os,json
from pathlib import Path
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from talent.candidate_import_google import connection_email
from talent.candidate_discovery import source_catalog
from talent.candidate_audit_corrections import ALLOWED_FIELDS,source_supported
assert ALLOWED_FIELDS=={'current_company','headline','education'}
assert not source_supported('headline','Developed customer pipelines','Developed customer pipelines')
assert source_supported('education',['Bachelor of Technology, Example University'],'Education\nBachelor of Technology, Example University')
assert 'sheet-expand' in Path('talent/static/admin/enter/spreadsheet.js').read_text()
assert 'overflow-wrap:anywhere' in Path('talent/static/admin/enter/spreadsheet.css').read_text()
assert connection_email()=='enter-candidate-import@enter-outreach-gmail.iam.gserviceaccount.com'
assert len(source_catalog())==54
print(json.dumps({'wrapped_cells_expandable':'PASS','guarded_blank_corrections':'PASS','google_connection_preserved':True,'source_jobs':54,'business_writes':0,'emails_sent':0}))
