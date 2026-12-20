"""Approve only the already reviewed additive migration; no migration writes here."""
import os,json
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from django.db import connection,migrations
from django.db.migrations.executor import MigrationExecutor
executor=MigrationExecutor(connection)
plan=executor.migration_plan([('talent','0082_admin_job_publication')])
assert len(plan)==1 and plan[0][0].name=='0082_admin_job_publication' and not plan[0][1],[(m.name,b) for m,b in plan]
ops=plan[0][0].operations
assert len(ops)==2 and all(isinstance(op,migrations.CreateModel) for op in ops)
assert {op.name for op in ops}=={'OpportunityPosting','OpportunityPublicationEvent'}
assert not {'talent_opportunityposting','talent_opportunitypublicationevent'} & set(connection.introspection.table_names())
print(json.dumps({'migration':'0082_admin_job_publication','operations':['CreateModel OpportunityPosting','CreateModel OpportunityPublicationEvent'],'existing_business_tables_modified':False}))
