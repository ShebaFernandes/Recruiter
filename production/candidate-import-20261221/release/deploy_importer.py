"""Authorized importer activation. Existing business rows and rollback services remain intact."""
import copy,fcntl,hashlib,json,os,subprocess,sys,time
from pathlib import Path
import deploy_base as b
P=b.P;SRC=b.SRC;C=b.C;G=b.G;BEFORE=b.BEFORE
NEW='enter-mumbai-test-backend-candidate-import-1';SERVICE='backend-candidate-import'
WORKER='enter-mumbai-test-worker-resume-name-1';WSERVICE='worker-resume-name'
SECRET=P/'google-import-service-account.json';TARGET='/run/enter-candidate-import/service-account.json'

def save(n,d):b.save(n,d)
def execpy(name,code):return b.out(['docker','exec','-i','-w','/app/backend',name,'python','-'],input=code,timeout=120)
def waithealthy(name):
 end=time.monotonic()+210
 while time.monotonic()<end:
  r=b.inspect(name);assert r['State']['Running'],name
  if r['State'].get('Health',{}).get('Status')=='healthy':return r
  time.sleep(2)
 raise AssertionError('Readiness deadline '+name)
def compose(path,*services):b.run(['docker','compose','--project-directory','/opt/enter/Recruiter','-p','enter-mumbai-test','-f',str(path),'up','-d','--no-deps','--no-build','--pull','never',*services],timeout=360)
def hashes(name,paths):
 code="import json,hashlib;from pathlib import Path;p=json.loads(input());print(json.dumps({k:hashlib.sha256((Path('/app/backend')/k).read_bytes()).hexdigest() for k in p}))"
 return json.loads(b.out(['docker','exec','-i',name,'python','-c',code],input=json.dumps(paths)))
def clonecheck(old,new,image):
 expected=copy.deepcopy(b.inspect(old));after=b.inspect(new);expected['Name']=after['Name'];expected['Config']['Labels']['com.docker.compose.service']=SERVICE
 for ep in expected['NetworkSettings']['Networks'].values():
  ep['Aliases']=sorted({new,SERVICE})
  if 'DNSNames' in ep:ep['DNSNames']=sorted({new,SERVICE})
 expected['Config']['Env']=[x for x in expected['Config']['Env'] if not x.startswith('CANDIDATE_IMPORT_GOOGLE_CREDENTIALS=')]+['CANDIDATE_IMPORT_GOOGLE_CREDENTIALS='+TARGET]
 mount=next(m for m in after['Mounts'] if m['Destination']==TARGET)
 assert mount['Source']==str(SECRET) and not mount['RW']
 expected['Mounts'].append(mount)
 if 'Mounts' in after['HostConfig']:
  hmount=next(m for m in after['HostConfig']['Mounts'] if m['Target']==TARGET)
  assert hmount['Source']==str(SECRET) and hmount['ReadOnly'] is True
  expected['HostConfig'].setdefault('Mounts',[]).append(hmount)
 else:
  binding=str(SECRET)+':'+TARGET+':ro'
  assert after['HostConfig'].get('Binds',[]).count(binding)==1
  expected['HostConfig'].setdefault('Binds',[]).append(binding)
 b.validate_replacement(expected,after,image);return after

def main():
 os.umask(0o077)
 lock=open('/run/lock/enter-candidate-deploy.lock','a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if (P/'attempt.json').exists():
  assert sys.argv[1:]==['--resume-mount-representation'], 'Inspect any earlier attempt before retry'
  assert (P/'rollback-verification.json').exists() and not (P/'schema-plan.json').exists()
  assert not (P/'attempt-before-mount-fix.json').exists()
  (P/'attempt.json').rename(P/'attempt-before-mount-fix.json')
 save('attempt.json',{'source_revision':b.REV,'started_at':time.time()})
 b.safety();save('drift-before.json',b.verify(BEFORE));b.public();save('backup-verification.json',b.backup_receipt())
 before_c=C.read_bytes();before_g=G.read_bytes();(P/'compose.before.private.json').write_bytes(before_c);(P/'gateway.before.private').write_bytes(before_g)
 rows=json.loads(b.out(['docker','inspect',*b.out(['docker','ps','-q']).split()]));originals=[r for r in rows if r['Name'].lstrip('/')!=WORKER and not r['Name'].startswith('/enter-restore-check-')];names=[r['Id'] for r in originals];ids={r['Name']:(r['Id'],r['State']['StartedAt']) for r in originals}
 protected=b.data_snapshot(b.OLD);save('data-before.private.json',protected)
 oldworker=b.inspect(WORKER);assert oldworker['Image']==BEFORE['resume_worker']['image_id']
 assert hashes(WORKER,['talent/storage_cleanup.py','talent/management/commands/enforce_ancillary_retention.py'])=={'talent/storage_cleanup.py':'b6cf9d1b62b100ddc3c0bb2890484576b17c27ed69b54ee602c774ec91eb1f92','talent/management/commands/enforce_ancillary_retention.py':'20c46539401a9ca709b0026102198ac2bed0d8648632a84e5fdcc1dd5ca24e5b'}
 key=json.loads(SECRET.read_text());assert key['client_email']=='enter-candidate-import@enter-outreach-gmail.iam.gserviceaccount.com';assert SECRET.stat().st_mode&0o077==0
 print('DRIFT_BACKUP_DATA_AND_PRIVATE_CONFIG_PASS',flush=True)
 image=b.build_image('enter-candidate-import:20261221-r1','backend/Dockerfile.production')
 workerimage=b.build_image('enter-import-cleanup-worker:20261221-r1','production/candidate-import-20261221/release/Worker.Dockerfile')
 save('built-images.json',{'api':image,'worker':workerimage,'source_revision':b.REV})
 runtime_code="import importlib.metadata as m,json,subprocess,hashlib;v={'packages':sorted((d.metadata['Name'],d.version) for d in m.distributions()),'apk':subprocess.check_output(['apk','info','-vv'],text=True)};print(hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest())"
 for name,target in [(b.OLD,image),(WORKER,workerimage)]:assert b.out(['docker','exec',name,'python','-c',runtime_code])==b.out(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--entrypoint','python',target,'-c',runtime_code])
 document=json.loads(before_c);assert SERVICE not in document['services'];clone=copy.deepcopy(document['services']['backend-job-duplicates']);clone.update(image=image,container_name=NEW,pull_policy='never');clone['environment']['CANDIDATE_IMPORT_GOOGLE_CREDENTIALS']=TARGET;clone.setdefault('volumes',[]).append({'type':'bind','source':str(SECRET),'target':TARGET,'read_only':True});document['services'][SERVICE]=clone
 proposed_g=b.gateway_proposal(before_g,'backend-job-duplicates',SERVICE)
 apionly=P/'compose.api.private.json';apionly.write_text(json.dumps(document,indent=2));compose(apionly,SERVICE)
 published=False;workerchanged=False;tx=None
 try:
  # Candidate runs no importer requests until only the two additive receipt migrations are approved.
  waithealthy(NEW);row=clonecheck(b.OLD,NEW,image);backhash=b.source_check(NEW)
  guard="""import os,json
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django;django.setup()
from django.db import connection,migrations
from django.db.migrations.executor import MigrationExecutor
p=MigrationExecutor(connection).migration_plan([('talent','0084_candidate_import_resume_uploads')]);assert [(m.name,rev) for m,rev in p]==[('0083_candidate_sheet_import',False),('0084_candidate_import_resume_uploads',False)]
assert all(isinstance(o,migrations.CreateModel) for o in p[0][0].operations)
assert all(isinstance(o,migrations.AddField) and o.model_name in ['candidateimportbatch','candidateimportrow'] for o in p[1][0].operations)
print(json.dumps({'only_additive_import_receipts':True}))
"""
  save('schema-plan.json',json.loads(execpy(NEW,guard)))
  b.run(['docker','exec','-w','/app/backend',NEW,'python','manage.py','migrate','--noinput'],timeout=120)
  b.run(['docker','exec','-w','/app/backend',NEW,'python','manage.py','makemigrations','--check','--dry-run'],timeout=120)
  save('read-only-acceptance.json',b.acceptance(NEW));b.assert_preserved(protected,b.data_snapshot(NEW))
  document['services'][WSERVICE]['image']=workerimage;proposed_c=json.dumps(document,indent=2).encode();candidate=P/'compose.candidate.private.json';candidate.write_bytes(proposed_c)
  b.validate_gateway(proposed_g);b.safety();save('drift-immediately-before.json',b.verify(BEFORE));b.same_originals(ids,names);assert C.read_bytes()==before_c and G.read_bytes()==before_g
  workerchanged=True;compose(candidate,WSERVICE);waithealthy(WORKER);b.validate_replacement(oldworker,b.inspect(WORKER),workerimage)
  workerpaths=set(BEFORE['resume_worker']['hashes'])|{'talent/candidate_import_models.py'};workerhash=hashes(WORKER,sorted(workerpaths));allowed={'talent/models.py','talent/storage_cleanup.py','talent/management/commands/enforce_ancillary_retention.py'}
  assert all(workerhash[k]==v for k,v in BEFORE['resume_worker']['hashes'].items() if k not in allowed)
  assert workerhash['talent/storage_cleanup.py']==backhash['talent/storage_cleanup.py'] and workerhash['talent/candidate_import_models.py']==backhash['talent/candidate_import_models.py']
  after=copy.deepcopy(BEFORE);after['source_revision']=b.REV;after['backend_hashes']=backhash
  for entry in after['containers']:
   if entry['name'].lstrip('/')==b.OLD:entry.update(name='/'+NEW,image_reference=image,image_id=image)
  after['active_api']=b.role_pin(row,backhash);after['active_api']['gateway_upstream']=SERVICE;after['candidate_import_rollback_api']=copy.deepcopy(BEFORE['active_api']);after['resume_worker']['image_id']=workerimage;after['resume_worker']['hashes']=workerhash
  after['compose_sha256']=b.sha(proposed_c);after['gateway_sha256']=b.sha(proposed_g);after['release']='enter-candidate-import-20261221-r1';after['candidate_import_release']={'source_revision':b.REV,'evidence_directory':str(P),'existing_profiles_applications_preserved':True,'google_readonly':True,'emails_sent':0,'imports_performed':0}
  save('expected-after.json',after)
  tx=b.GatewayFile(G,before_g,proposed_g,P/'gateway-transaction', lambda: b.require_container(NEW));pending=C.with_name(C.name+'.candidate-import.pending');pending.write_bytes(proposed_c);pending.chmod(0o600);os.replace(pending,C);published=True;tx.apply();b.reload(proposed_g);b.require_public()
  for _ in range(6):b.public();assert b.inspect(NEW)['State']['Health']['Status']=='healthy';time.sleep(2)
  final=b.data_snapshot(NEW);b.assert_preserved(protected,final);save('data-after.private.json',final);save('drift-after.json',b.verify(after));b.same_originals(ids,names)
  summary={'status':'deployed-and-verified','source_revision':b.REV,'api_image':image,'worker_image':workerimage,'profiles_preserved':len(protected['CandidateProfile']),'career_applications_preserved':len(protected['CareerApplication']),'opportunity_applications_preserved':len(protected['OpportunityApplication']),'source_jobs':54,'imports_performed':0,'emails_sent':0};save('result.json',summary);print(json.dumps(summary),flush=True)
 except BaseException:
  if tx:tx.restore();b.reload(before_g)
  if published:pending=C.with_name(C.name+'.candidate-import.rollback');pending.write_bytes(before_c);pending.chmod(0o600);os.replace(pending,C)
  if workerchanged:compose(P/'compose.before.private.json',WSERVICE);waithealthy(WORKER)
  b.public();save('rollback-verification.json',b.verify(BEFORE));raise
if __name__=='__main__':main()
