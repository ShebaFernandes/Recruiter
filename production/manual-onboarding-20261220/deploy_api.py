"""Approved API-only handover. Holds the deployment lock; preserves all prior services/data."""
import copy,fcntl,hashlib,json,os,shutil,subprocess,sys,time,urllib.request
from pathlib import Path
P=Path('/var/lib/enter-manual-onboarding-20261220-r3')
SRC=P/'source'
sys.path.insert(0,str(SRC/'production/acceptance'))
from api_baseline_contract import active_checks,role_pin
from active_api_contract import api_target,frontend_target
from warm_api_handover import GatewayFile,gateway_proposal
from auth_signup_gate import require_container,require_public
from job_alert_replacement import validate_replacement
C=Path('/opt/enter/Recruiter/compose.mumbai-test.json')
G=Path('/var/lib/enter-mumbai-final-cutover-20261120/Caddyfile.production')
OLD='enter-mumbai-test-backend-resume-notice-1'
NEW='enter-mumbai-test-backend-manual-invitations-1'
SERVICE='backend-manual-invitations'
EDGE='enter-mumbai-test-edge-1'
BEFORE=json.loads((P/'reconciled-before.json').read_text())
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

def accounts(name,accept=False):
 cmd=['docker','exec','-i','-w','/app/backend']
 if accept:cmd+=['-e','VERIFY_MANUAL_INVITATION=1']
 cmd += [name,'python','-']
 return json.loads(out(cmd,input=(P/'read_acceptance.py').read_text()))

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
 run(['docker','exec','-i',EDGE,'sh','-c','umask 077; cat > /tmp/enter-manual-invitations.Caddyfile'],input=data.decode())
 run(['docker','exec',EDGE,'caddy','validate','--config','/tmp/enter-manual-invitations.Caddyfile','--adapter','caddyfile'])
 adapted=json.loads(out(['docker','exec',EDGE,'caddy','adapt','--config','/tmp/enter-manual-invitations.Caddyfile','--adapter','caddyfile']))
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

def main():
 os.umask(0o077)
 lock=open('/run/lock/enter-candidate-deploy.lock','a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 assert not (P/'attempt.json').exists(),'release already attempted; inspect before retry'
 save('attempt.json',{'started_at':time.time(),'source_revision':REV})
 safety();save('drift-before.json',verify(BEFORE));public()
 before_c=C.read_bytes();before_g=G.read_bytes()
 (P/'compose.before.private.json').write_bytes(before_c)
 (P/'gateway.before.private').write_bytes(before_g)
 original_names=out(['docker','ps','-q']).split()
 original_rows=json.loads(out(['docker','inspect',*original_names]))
 identities={r['Name']:(r['Id'],r['State']['StartedAt']) for r in original_rows}
 protected=accounts(OLD);save('accounts-before.private.json',protected)
 # The service performs checksum readback, isolated PostgreSQL restore and integrity checks.
 from datetime import datetime,timezone
 finished=out(['systemctl','show','enter-backup.service','-p','ExecMainExitTimestamp','--value'])
 completed=datetime.strptime(finished,'%a %Y-%m-%d %H:%M:%S %Z').replace(tzinfo=timezone.utc)
 assert 0<time.time()-completed.timestamp()<7200,'verified backup exceeds two-hour freshness limit'
 assert out(['systemctl','show','enter-backup.service','-p','Result','--value'])=='success'
 journal=out(['journalctl','-u','enter-backup.service','-n','15','--no-pager'])
 (P/'backup-receipt.log').write_text(journal)
 assert '"backup": "PASS"' in journal and '"restore": "PASS"' in journal,'fresh backup receipt missing'
 print('FRESH_BACKUP_AND_RESTORE_PASS',flush=True)
 safety()
 build=['docker','build','--memory=1073741824','--cpu-quota=100000','-f','backend/Dockerfile.production','-t','enter-backend:manual-invitations-20261220-r3','.']
 with (P/'build.log').open('w') as log:subprocess.run(build,cwd=SRC,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=1200)
 image=json.loads(out(['docker','image','inspect','enter-backend:manual-invitations-20261220-r3']))[0]['Id']
 runtime_code="import importlib.metadata as m,json,subprocess,hashlib; v={'packages':sorted((d.metadata['Name'],d.version) for d in m.distributions()),'apk':subprocess.check_output(['apk','info','-vv'],text=True)}; print(hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest())"
 old_runtime=out(['docker','exec',OLD,'python','-c',runtime_code])
 new_runtime=out(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--memory','268435456','--entrypoint','python',image,'-c',runtime_code])
 assert old_runtime==new_runtime,'runtime package inventory changed'
 save('built-image.json',{'image_id':image,'source_revision':REV,'runtime_packages_unchanged':True,'runtime_inventory_sha256':old_runtime})
 print('CANONICAL_IMAGE_BUILT',image,flush=True)
 document=json.loads(before_c)
 assert SERVICE not in document['services']
 clone=copy.deepcopy(document['services']['backend-resume-notice'])
 assert not clone.get('ports') and not clone.get('network_mode')
 assert clone.get('networks')=={'default':{}},'review network cloning first'
 clone.update(image=image,container_name=NEW,pull_policy='never')
 document['services'][SERVICE]=clone
 proposed_c=json.dumps(document,indent=2).encode()
 proposed_g=gateway_proposal(before_g,'backend-resume-notice',SERVICE)
 assert C.read_bytes()==before_c and G.read_bytes()==before_g
 candidate_file=P/'compose.candidate.private.json';candidate_file.write_bytes(proposed_c)
 compose=['docker','compose','--project-directory','/opt/enter/Recruiter','-p','enter-mumbai-test','-f',str(candidate_file)]
 run(compose+['up','-d','--no-deps','--no-build','--pull','never',SERVICE],timeout=180)
 tx=None;published=False
 try:
  deadline=time.monotonic()+180
  while time.monotonic()<deadline:
   row=inspect(NEW)
   assert row['State']['Running'],'candidate stopped'
   if row['State'].get('Health',{}).get('Status')=='healthy':break
   time.sleep(2)
  else:raise AssertionError('candidate readiness deadline')
  expected=copy.deepcopy(inspect(OLD));expected['Name']='/'+NEW
  expected['Config']['Labels']['com.docker.compose.service']=SERVICE
  for endpoint in expected['NetworkSettings']['Networks'].values():
   endpoint['Aliases']=sorted({NEW,SERVICE})
   if 'DNSNames' in endpoint:endpoint['DNSNames']=sorted({NEW,SERVICE})
  validate_replacement(expected,row,image)
  hashes=source_check(NEW)
  check=accounts(NEW,True)
  assert check['protected_accounts']==protected['protected_accounts'],'protected accounts changed before activation'
  assert check['emails_sent']==0 and check['invitation_submissions']==0
  run(['docker','exec','-w','/app/backend',NEW,'python','manage.py','migrate','--check'],timeout=90)
  run(['docker','exec','-w','/app/backend',NEW,'python','manage.py','makemigrations','--check','--dry-run'],timeout=90)
  print('SOURCE_RUNTIME_AND_READ_ONLY_FORM_PASS',flush=True)
  after=copy.deepcopy(BEFORE)
  after['source_revision']=REV
  after['backend_hashes']=hashes
  after['containers']=[{**x,'name':'/'+NEW,'image_reference':image,'image_id':image} if x['name'].lstrip('/')==OLD else x for x in after['containers']]
  after['active_api']=role_pin(row,hashes);after['active_api']['gateway_upstream']=SERVICE
  after['manual_onboarding_rollback_api']=copy.deepcopy(BEFORE['active_api'])
  after['compose_sha256']=sha(proposed_c);after['gateway_sha256']=sha(proposed_g)
  after['manual_onboarding_release']={'source_revision':REV,'previous_application_source_revision':BEFORE['source_revision'],'candidate_profiles_preserved':True,'automatic_grants':0,'invitation_submissions':0,'emails_sent':0,'frontend_and_workers_unchanged':True,'migrations_run':False,'evidence_directory':str(P)}
  after['release']='enter-manual-onboarding-20261220-r3'
  # Record the expected state before traffic mutation, never adopt observed drift.
  save('expected-after.json',after)
  validate_gateway(proposed_g);safety();save('drift-immediately-before.json',verify(BEFORE))
  current=json.loads(out(['docker','inspect',*original_names]))
  assert {r['Name']:(r['Id'],r['State']['StartedAt']) for r in current}==identities
  assert C.read_bytes()==before_c and G.read_bytes()==before_g
  tx=GatewayFile(G,before_g,proposed_g,P/'gateway-transaction', lambda: require_container(NEW))
  tmp=C.with_name(C.name+'.manual-invitations.pending');tmp.write_bytes(proposed_c);os.chmod(tmp,0o600);os.replace(tmp,C);published=True
  tx.apply()
  assert out(['docker','exec',EDGE,'cat','/etc/caddy/Caddyfile']).encode().strip()==proposed_g.strip()
  reload(proposed_g);require_public();public()
  for _ in range(6):
   assert inspect(NEW)['State']['Health']['Status']=='healthy'
   public();time.sleep(2)
  final=accounts(NEW,True)
  assert final['protected_accounts']==protected['protected_accounts'],'protected accounts changed'
  save('drift-after.json',verify(after))
  current=json.loads(out(['docker','inspect',*original_names]))
  assert {r['Name']:(r['Id'],r['State']['StartedAt']) for r in current}==identities
  result={'status':'deployed-and-verified','source_revision':REV,'image_id':image,'seven_accounts_unchanged':True,'candidate_profiles_and_credentials_unchanged':True,'emails_sent':0,'invitation_submissions':0,'all_original_services_retained':True,'website_healthy':True,'verified_at_utc':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()}
  save('result.json',result);print(json.dumps(result),flush=True)
 except BaseException:
  if tx is not None:tx.restore();reload(before_g)
  if published:
   assert C.read_bytes()==proposed_c
   tmp=C.with_name(C.name+'.manual-invitations.rollback');tmp.write_bytes(before_c);os.chmod(tmp,0o600);os.replace(tmp,C)
  public();save('rollback-verification.json',verify(BEFORE))
  print('ORIGINAL_TRAFFIC_PRESERVED_OR_RESTORED',flush=True)
  raise

if __name__=='__main__':main()
