"""Approved v1.9 Google registration handover with guarded rollback."""
import copy,fcntl,hashlib,json,os,shutil,subprocess,sys,time,urllib.request
from pathlib import Path
P=Path('/var/lib/enter-google-signup-v19-20261222-r2')
SRC=P/'source'
sys.path.insert(0,str(SRC/'production/acceptance'))
from api_baseline_contract import active_checks,role_pin
from active_api_contract import api_target,frontend_target
from warm_api_handover import GatewayFile,gateway_proposal
from auth_signup_gate import require_container,require_public
from job_alert_replacement import validate_replacement
from monitor_source_handover import replace_monitor
C=Path('/opt/enter/Recruiter/compose.mumbai-test.json')
G=Path('/var/lib/enter-mumbai-final-cutover-20261120/Caddyfile.production')
MONITOR=Path('/var/lib/enter-mumbai-production-prep/ops/monitor_safe.py')
OLD='enter-mumbai-test-backend-admin-filters-1'
NEW='enter-mumbai-test-backend-google-signup-v19-1'
SERVICE='backend-google-signup-v19'
OLD_SERVICE='backend-admin-filters'
EDGE='enter-mumbai-test-edge-1'
BEFORE=json.loads((P/'before.json').read_text())
MANIFEST=json.loads((SRC/'production/source-manifest.json').read_text())['source_files']
REV=(P/'source-revision.txt').read_text().strip()

def run(args,timeout=120,**kw):
 return subprocess.run(args,check=True,capture_output=True,text=True,timeout=timeout,**kw)
def out(args,**kw):return run(args,**kw).stdout.strip()
def save(name,obj):
 p=P/name;p.write_text(json.dumps(obj,indent=2)+'\n');p.chmod(0o600)
def inspect(name):return json.loads(out(['docker','inspect',name]))[0]
def sha(data):return hashlib.sha256(data).hexdigest()

def verify(baseline):
 payload={'frontend_name':frontend_target(baseline),'api_name':api_target(baseline),'active_api':baseline.get('active_api'),'standby_api':baseline.get('standby_api'),'backend_files':list(baseline['backend_hashes']),'resume_worker':baseline.get('resume_worker'),'job_alert_worker':baseline.get('job_alert_worker')}
 obs=json.loads(out(['python3',str(P/'live_probe.py')],input=json.dumps(payload)))
 checks={'healthy':obs['api_healthy'],'images':obs['images']=={x['name']:x['image_id'] for x in baseline['containers']},'frontend':obs['frontend_hashes']==baseline['all_frontend_public_hashes'],'backend':obs['backend_hashes']==baseline['backend_hashes'],'catalog':obs['catalog']==baseline['public_catalog'],'compose':obs['compose_sha256']==baseline['compose_sha256'],'gateway':obs['gateway_sha256']==baseline['gateway_sha256'],'backup':obs['backup_verifier_sha256']==baseline['backup_verifier_sha256']}
 checks.update(active_checks(baseline,obs))
 for key,fields in [('resume_worker',['image_id','hashes']),('job_alert_worker',['image_id','hashes','resources','healthcheck'])]:
  checks[key]=obs[key]=={k:baseline[key][k] for k in fields}
 helper=baseline['job_alert_warm_health_release']
 checks['mounted_job_health_helper']=sha(Path(helper['helper_path']).read_bytes())==helper['helper_sha256']
 assert all(checks.values()),checks
 return checks

def data_snapshot(name):
 return json.loads(out(['docker','exec','-i','-w','/app/backend',name,'python','-'],input=(P/'inspect_data.py').read_text()))

def assert_preserved(before,after):
 for kind,rows in before.items():
  assert all(key in after[kind] and after[kind][key]==value for key,value in rows.items()), 'Existing business data changed: '+kind

def assert_live_data_equivalent(before):
 # Candidates can submit while the image builds. Compare both services against
 # the same live database and retain the old ownership contract.
 for _ in range(3):
  active=data_snapshot(OLD);candidate=data_snapshot(NEW)
  for kind,rows in before.items():
   assert set(rows).issubset(active[kind]), 'Existing business record disappeared: '+kind
  assert all(active['candidate_ownership'][key]==value
             for key,value in before['candidate_ownership'].items()), 'Candidate owner changed'
  if active==candidate:
   return {'same_live_business_data':True,
           'concurrent_profile_updates':sum(
               active['CandidateProfile'][key]!=value
               for key,value in before['CandidateProfile'].items()),
           'new_resumes':len(active['Resume'])-len(before['Resume']),
           'new_work_experience':len(active['WorkExperience'])-len(before['WorkExperience'])}
  time.sleep(1)
 raise AssertionError('Active and warm services disagree on live business data')

def acceptance(name):
 return json.loads(out(['docker','exec','-i','-w','/app/backend',name,'python','-'],input=(P/'read_acceptance.py').read_text(),timeout=300))

def file_hashes(name,path,image=False):
 command=['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--entrypoint','sh',name,'-c'] if image else ['docker','exec',name,'sh','-c']
 lines=out(command+['find '+path+r' -type f -exec sha256sum {} \;']).splitlines()
 return {line.split(None,1)[1].removeprefix(path+'/'):line.split()[0] for line in lines}


def source_check(name):
 expected={k[8:]:v for k,v in MANIFEST.items() if k.startswith('backend/')}
 code="import json,hashlib;from pathlib import Path; p=json.loads(input()); print(json.dumps({k:hashlib.sha256((Path('/app/backend')/k).read_bytes()).hexdigest() for k in p}))"
 actual=json.loads(out(['docker','exec','-i',name,'python','-c',code],input=json.dumps(list(expected))))
 assert actual==expected,'canonical image source differs'
 return expected

def public():
 for path in ['/','/opportunities/','/api/v1/health/ready/','/admin/login/']:
  with urllib.request.urlopen('https://enter.careers'+path,timeout=15) as r:assert r.status==200

def safety():
 assert shutil.disk_usage('/').free>5*1024**3,'disk gate'
 available=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))*1024
 assert available>1280*1024**2,'memory gate'
 for name in [OLD,'enter-mumbai-test-worker-resume-name-1','enter-mumbai-test-candidate-job-alerts-1','enter-mumbai-test-db-1','enter-mumbai-test-scanner-1']:
  r=inspect(name);assert r['State']['Running'] and r['State'].get('Health',{}).get('Status','healthy')=='healthy',name

def validate_gateway(data):
 run(['docker','exec','-i',EDGE,'sh','-c','umask 077; cat > /tmp/enter-google-signup-v19.Caddyfile'],input=data.decode())
 run(['docker','exec',EDGE,'caddy','validate','--config','/tmp/enter-google-signup-v19.Caddyfile','--adapter','caddyfile'])
 adapted=json.loads(out(['docker','exec',EDGE,'caddy','adapt','--config','/tmp/enter-google-signup-v19.Caddyfile','--adapter','caddyfile']))
 assert adapted.get('admin',{}).get('disabled') is True
 return adapted

def reload(data):
 expected=validate_gateway(data)
 run(['docker','kill','--signal=USR1',EDGE])
 deadline=time.monotonic()+15
 while time.monotonic()<deadline:
  if json.loads(out(['docker','exec',EDGE,'cat','/config/caddy/autosave.json']))==expected:return
  time.sleep(.25)
 raise AssertionError('proxy reload unverified')

def backup_receipt():
 from datetime import datetime,timezone
 finished=out(['systemctl','show','enter-backup.service','-p','ExecMainExitTimestamp','--value'])
 completed=datetime.strptime(finished,'%a %Y-%m-%d %H:%M:%S %Z').replace(tzinfo=timezone.utc)
 assert 0<time.time()-completed.timestamp()<7200,'Verified backup exceeds two-hour freshness limit'
 assert out(['systemctl','show','enter-backup.service','-p','Result','--value'])=='success'
 journal=out(['journalctl','-u','enter-backup.service','-n','15','--no-pager'])
 assert '"backup": "PASS"' in journal and '"restore": "PASS"' in journal
 (P/'backup-receipt.log').write_text(journal)
 return {'readback':'PASS','isolated_restore':'PASS','verified_at_utc':completed.isoformat()}

def build_image(tag,dockerfile,*,target=None):
 args=['docker','build','--memory=1073741824','--cpu-quota=100000','-f',dockerfile,'-t',tag]
 if target:args+=['--target',target]
 with (P/(tag.split(':')[0]+'.build.log')).open('w') as log:
  subprocess.run(args+['.'],cwd=SRC,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=1500)
 return json.loads(out(['docker','image','inspect',tag]))[0]['Id']

def clone_check(old,new,image,service,changes):
 expected=copy.deepcopy(inspect(old));after=inspect(new);expected['Name']=after['Name']
 expected['Config']['Labels']['com.docker.compose.service']=service
 env=dict(item.split('=',1) for item in expected['Config']['Env'])
 assert all(key in env for key in changes), 'Missing existing legal configuration key'
 env.update(changes)
 expected['Config']['Env']=[key+'='+value for key,value in env.items()]
 for endpoint in expected['NetworkSettings']['Networks'].values():
  endpoint['Aliases']=sorted({new,service})
  if 'DNSNames' in endpoint:endpoint['DNSNames']=sorted({new,service})
 validate_replacement(expected,after,image)
 return after

def same_originals(ids,names):
 current=json.loads(out(['docker','inspect',*names]))
 assert {r['Name']:(r['Id'],r['State']['StartedAt']) for r in current}==ids,'An original service was restarted'

def main():
 os.umask(0o077)
 lock=open('/run/lock/enter-candidate-deploy.lock','a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 assert not (P/'attempt.json').exists(), 'Inspect any prior attempt before retry'
 save('attempt.json',{'source_revision':REV,'started_at':time.time()})
 safety();save('drift-before.json',verify(BEFORE));public();save('backup-verification.json',backup_receipt())
 before_c=C.read_bytes();before_g=G.read_bytes();before_m=MONITOR.read_bytes()
 new_m=(SRC/'production/monitoring/monitor_safe.py').read_bytes()
 assert sha(before_m)==BEFORE['api_monitoring']['monitor_source_sha256']
 compile(new_m,str(MONITOR),'exec')
 (P/'compose.before.private.json').write_bytes(before_c);(P/'gateway.before.private').write_bytes(before_g)
 (P/'monitor.before.private.py').write_bytes(before_m)
 names=out(['docker','ps','-q']).split();rows=json.loads(out(['docker','inspect',*names]))
 # A warm candidate from a stopped pre-activation attempt is not an original service.
 names=[row['Id'] for row in rows if row['Name']!='/'+NEW]
 ids={row['Name']:(row['Id'],row['State']['StartedAt']) for row in rows
      if row['Name']!='/'+NEW}
 protected=data_snapshot(OLD);save('data-before.private.json',protected)
 print('DRIFT_BACKUP_AND_EXISTING_JOBS_APPLICATIONS_PASS',flush=True)
 image=build_image('enter-google-signup-v19:20261222-r2','backend/Dockerfile.production')
 runtime_code="import importlib.metadata as m,json,subprocess,hashlib;v={'packages':sorted((d.metadata['Name'],d.version) for d in m.distributions()),'apk':subprocess.check_output(['apk','info','-vv'],text=True)};print(hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest())"
 runtime=out(['docker','exec',OLD,'python','-c',runtime_code])
 assert out(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--memory','268435456','--entrypoint','python',image,'-c',runtime_code])==runtime
 save('built-image.json',{'image_id':image,'source_revision':REV,'runtime_packages_unchanged':True,'runtime_inventory_sha256':runtime})
 print('CANONICAL_API_IMAGE_BUILT',image,flush=True)
 document=json.loads(before_c);assert SERVICE not in document['services']
 clone=copy.deepcopy(document['services'][OLD_SERVICE])
 assert clone.get('networks')=={'default':{}} and not clone.get('ports')
 approval=SRC/'production/source/review/google-signup-v1.9-consolidated/PRODUCTION_APPROVAL.json'
 approved=json.loads(approval.read_bytes())
 docs=approved['documents']
 changes={
  'LEGAL_EFFECTIVE_DATE':'2026-12-22',
  'LEGAL_PRIVACY_VERSION':docs['privacy']['version'],
  'LEGAL_PRIVACY_SHA256':docs['privacy']['sha256'],
  'LEGAL_PRIVACY_EFFECTIVE_DATE':'2026-12-22',
  'LEGAL_TERMS_VERSION':docs['terms']['version'],
  'LEGAL_TERMS_SHA256':docs['terms']['sha256'],
  'LEGAL_RESUME_SERVICE_PRIVACY_SHA256':docs['privacy']['sha256'],
  'GOOGLE_SIGNUP_APPROVAL_FILE':'/app/review/google-signup-v1.9-consolidated/PRODUCTION_APPROVAL.json',
  'GOOGLE_SIGNUP_APPROVAL_SHA256':sha(approval.read_bytes()),
 }
 environment=clone['environment']
 if isinstance(environment,dict):
  assert all(key in environment for key in changes)
  environment.update(changes)
 else:
  values=dict(item.split('=',1) for item in environment)
  assert all(key in values for key in changes)
  values.update(changes)
  clone['environment']=[key+'='+value for key,value in values.items()]
 clone.update(image=image,container_name=NEW,pull_policy='never');document['services'][SERVICE]=clone
 proposed_c=json.dumps(document,indent=2).encode()
 proposed_g=gateway_proposal(before_g,OLD_SERVICE,SERVICE)
 candidate=P/'compose.candidate.private.json';candidate.write_bytes(proposed_c)
 run(['docker','compose','--project-directory','/opt/enter/Recruiter','-p','enter-mumbai-test','-f',str(candidate),'up','-d','--no-deps','--no-build','--pull','never',SERVICE],timeout=180)
 tx=None;published=False;monitor_published=False
 try:
  until=time.monotonic()+180
  while time.monotonic()<until:
   row=inspect(NEW);assert row['State']['Running']
   if row['State'].get('Health',{}).get('Status')=='healthy':break
   time.sleep(2)
  else:raise AssertionError('Candidate readiness deadline')
  row=clone_check(OLD,NEW,image,SERVICE,changes);hashes=source_check(NEW)
  run(['docker','exec','-w','/app/backend',NEW,'python','manage.py','migrate','--check'],timeout=90)
  run(['docker','exec','-w','/app/backend',NEW,'python','manage.py','makemigrations','--check','--dry-run'],timeout=90)
  save('read-only-acceptance.json',acceptance(NEW))
  save('business-data-before-switch.json',assert_live_data_equivalent(protected))
  after=copy.deepcopy(BEFORE);after['source_revision']=REV;after['backend_hashes']=hashes
  for entry in after['containers']:
   if entry['name'].lstrip('/')==OLD:entry.update(name='/'+NEW,image_reference=image,image_id=image)
  after['active_api']=role_pin(row,hashes);after['active_api']['gateway_upstream']=SERVICE
  after['google_signup_rollback_api']=copy.deepcopy(BEFORE['active_api'])
  after['compose_sha256']=sha(proposed_c);after['gateway_sha256']=sha(proposed_g)
  after['api_monitoring']['monitor_source_sha256']=sha(new_m)
  after['release']='enter-google-signup-v19-20261222-r2'
  after['google_signup_release']={'source_revision':REV,'evidence_directory':str(P),'no_migrations':True,'original_source_jobs':54,'existing_jobs_and_applications_preserved':True,'frontend_and_workers_unchanged':True,'job_posts_by_deployment':0,'emails_sent':0}
  save('expected-after.json',after)
  validate_gateway(proposed_g);safety();public();save('drift-immediately-before.json',verify(BEFORE));same_originals(ids,names)
  assert C.read_bytes()==before_c and G.read_bytes()==before_g
  tx=GatewayFile(G,before_g,proposed_g,P/'gateway-transaction', lambda: require_container(NEW))
  pending=C.with_name(C.name+'.google-signup-v19.pending');pending.write_bytes(proposed_c);os.chmod(pending,0o600);os.replace(pending,C);published=True
  tx.apply();reload(proposed_g);require_public()
  for _ in range(6):
   public();assert inspect(NEW)['State']['Health']['Status']=='healthy';time.sleep(2)
  replace_monitor(MONITOR,before_m,new_m);monitor_published=True
  assert MONITOR.read_bytes()==new_m
  save('business-data-after-switch.json',assert_live_data_equivalent(protected))
  final=data_snapshot(NEW)
  save('data-after.private.json',final);save('drift-after.json',verify(after));same_originals(ids,names)
  summary={'status':'deployed-and-verified','source_revision':REV,'image_id':image,'original_source_jobs':54,'managed_jobs_preserved':len(protected['OpportunityPosting']),'career_applications_preserved':len(protected['CareerApplication']),'opportunity_applications_preserved':len(protected['OpportunityApplication']),'candidate_ownerships_preserved':len(protected['candidate_ownership']),'profiles_preserved':len(protected['CandidateProfile']),'existing_import_rows_preserved':len(protected['CandidateImportRow']),'frontend_and_workers_unchanged':True,'monitoring_signup_alert_enabled':True,'migrations_run':False,'jobs_published_by_deployment':0,'emails_sent':0,'verified_at_utc':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()}
  save('result.json',summary);print(json.dumps(summary),flush=True)
 except BaseException:
  if tx is not None:tx.restore();reload(before_g)
  if published:
   assert C.read_bytes()==proposed_c
   pending=C.with_name(C.name+'.google-signup-v19.rollback');pending.write_bytes(before_c);os.chmod(pending,0o600);os.replace(pending,C)
  if monitor_published:replace_monitor(MONITOR,new_m,before_m,require_timer=False)
  public();save('rollback-verification.json',verify(BEFORE));raise

if __name__=='__main__':main()
