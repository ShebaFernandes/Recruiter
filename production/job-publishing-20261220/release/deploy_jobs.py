"""Authorized job-publishing API/frontend handover; preserves original services and business data."""
import copy,fcntl,hashlib,json,os,shutil,subprocess,sys,time,urllib.request
from pathlib import Path
P=Path('/var/lib/enter-job-publishing-20261220-r1')
SRC=P/'source'
sys.path.insert(0,str(SRC/'production/acceptance'))
from api_baseline_contract import active_checks,role_pin
from active_api_contract import api_target,frontend_target
from warm_api_handover import GatewayFile,gateway_proposal
from auth_signup_gate import require_container,require_public
from job_alert_replacement import validate_replacement
C=Path('/opt/enter/Recruiter/compose.mumbai-test.json')
G=Path('/var/lib/enter-mumbai-final-cutover-20261120/Caddyfile.production')
OLD='enter-mumbai-test-backend-manual-invitations-1'
NEW='enter-mumbai-test-backend-job-publishing-1'
SERVICE='backend-job-publishing'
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

def acceptance(name):
 return json.loads(out(['docker','exec','-i','-w','/app/backend',name,'python','-'],input=(P/'read_acceptance.py').read_text()))

def file_hashes(name,path,image=False):
 command=['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--entrypoint','sh',name,'-c'] if image else ['docker','exec',name,'sh','-c']
 lines=out(command+['find '+path+r' -type f -exec sha256sum {} \;']).splitlines()
 return {line.split(None,1)[1].removeprefix(path+'/'):line.split()[0] for line in lines}

FOLD='enter-mumbai-test-frontend-resume-notice-1'
FNEW='enter-mumbai-test-frontend-job-publishing-1'
FSERVICE='frontend-job-publishing'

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
 run(['docker','exec','-i',EDGE,'sh','-c','umask 077; cat > /tmp/enter-job-publishing.Caddyfile'],input=data.decode())
 run(['docker','exec',EDGE,'caddy','validate','--config','/tmp/enter-job-publishing.Caddyfile','--adapter','caddyfile'])
 adapted=json.loads(out(['docker','exec',EDGE,'caddy','adapt','--config','/tmp/enter-job-publishing.Caddyfile','--adapter','caddyfile']))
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

def clone_check(old,new,image,service):
 expected=copy.deepcopy(inspect(old));after=inspect(new);expected['Name']=after['Name']
 expected['Config']['Labels']['com.docker.compose.service']=service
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
 assert not (P/'attempt.json').exists(),'Attempt consumed; inspect retained evidence before retry'
 save('attempt.json',{'source_revision':REV,'started_at':time.time()})
 safety();save('drift-before.json',verify(BEFORE));public();save('backup-verification.json',backup_receipt())
 before_c=C.read_bytes();before_g=G.read_bytes()
 (P/'compose.before.private.json').write_bytes(before_c);(P/'gateway.before.private').write_bytes(before_g)
 names=out(['docker','ps','-q']).split()
 originals=json.loads(out(['docker','inspect',*names]))
 identities={r['Name']:(r['Id'],r['State']['StartedAt']) for r in originals}
 protected=data_snapshot(OLD);save('business-data-before.private.json',protected)
 print('DRIFT_BACKUP_AND_DATA_PREFLIGHT_PASS',flush=True)
 api_image=build_image('enter-job-api:20261220-r1','backend/Dockerfile.production')
 runtime_code="import importlib.metadata as m,json,subprocess,hashlib;v={'packages':sorted((d.metadata['Name'],d.version) for d in m.distributions()),'apk':subprocess.check_output(['apk','info','-vv'],text=True)};print(hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest())"
 runtime_before=out(['docker','exec',OLD,'python','-c',runtime_code])
 runtime_after=out(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--memory','268435456','--entrypoint','python',api_image,'-c',runtime_code])
 assert runtime_before==runtime_after,'API runtime package change'
 print('CANONICAL_API_IMAGE_BUILT',api_image,flush=True)
 safety();public()
 front_builder=build_image('enter-job-front-builder:20261220-r1','frontend/Dockerfile',target='build')
 # A distinct pre-activation builder artifact supplies the expected frontend assets.
 built_assets=file_hashes(front_builder,'/app/production/source/frontend/dist',image=True)
 assert 'index.html' in built_assets and any(k.endswith('.js') for k in built_assets)
 front_image=build_image('enter-job-front:20261220-r1','frontend/Dockerfile')
 expected_assets={**BEFORE['all_frontend_public_hashes'],**built_assets}
 assert file_hashes(front_image,'/usr/share/nginx/html',image=True)==expected_assets,'Frontend differs from canonical builder + retained previous assets'
 front_packages=out(['docker','exec',FOLD,'apk','info','-vv'])
 assert out(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--entrypoint','sh',front_image,'-c','apk info -vv'])==front_packages,'Frontend runtime package change'
 save('built-images.json',{'source_revision':REV,'api_image':api_image,'frontend_image':front_image,'frontend_builder':front_builder,'api_runtime_inventory_sha256':runtime_before,'runtime_packages_unchanged':True,'expected_frontend_files':len(expected_assets),'retained_previous_assets':True})
 print('CANONICAL_FRONTEND_IMAGE_AND_ASSET_PARITY_PASS',front_image,flush=True)
 document=json.loads(before_c)
 for service,old_service,new_name,image in [(SERVICE,'backend-manual-invitations',NEW,api_image),(FSERVICE,'frontend-resume-notice',FNEW,front_image)]:
  assert service not in document['services']
  clone=copy.deepcopy(document['services'][old_service])
  assert not clone.get('ports') and not clone.get('network_mode')
  assert clone.get('networks')=={'default':{}}
  clone.update(image=image,container_name=new_name,pull_policy='never')
  document['services'][service]=clone
 proposed_c=json.dumps(document,indent=2).encode()
 proposed_g=gateway_proposal(before_g,'backend-manual-invitations',SERVICE)
 old_front='reverse_proxy frontend-resume-notice:80';new_front='reverse_proxy '+FSERVICE+':80'
 assert sum(line.strip()==old_front for line in proposed_g.decode().splitlines())==1
 proposed_g=''.join(line.replace(old_front,new_front) if line.strip()==old_front else line for line in proposed_g.decode().splitlines(keepends=True)).encode()
 assert proposed_g.replace(new_front.encode(),old_front.encode()).replace(('reverse_proxy '+SERVICE+':8000').encode(),b'reverse_proxy backend-manual-invitations:8000')==before_g
 candidate=P/'compose.candidate.private.json';candidate.write_bytes(proposed_c)
 compose=['docker','compose','--project-directory','/opt/enter/Recruiter','-p','enter-mumbai-test','-f',str(candidate)]
 run(compose+['up','-d','--no-deps','--no-build','--pull','never',SERVICE,FSERVICE],timeout=180)
 tx=None;published=False;schema_applied=False
 try:
  deadline=time.monotonic()+180
  while time.monotonic()<deadline:
   row=inspect(NEW);assert row['State']['Running']
   assert inspect(FNEW)['State']['Running']
   if row['State'].get('Health',{}).get('Status')=='healthy':break
   time.sleep(2)
  else:raise AssertionError('Candidate API readiness deadline')
  row=clone_check(OLD,NEW,api_image,SERVICE);clone_check(FOLD,FNEW,front_image,FSERVICE)
  api_hashes=source_check(NEW)
  assert file_hashes(FNEW,'/etc/nginx')==file_hashes(FOLD,'/etc/nginx'),'Frontend proxy/security config changed'
  probe="import urllib.request,hashlib; r=urllib.request.urlopen('http://frontend-job-publishing/',timeout=5); assert r.status==200; print(hashlib.sha256(r.read()).hexdigest())"
  for _ in range(6):assert out(['docker','exec',OLD,'python','-c',probe])==built_assets['index.html']
  assert_preserved(protected,data_snapshot(NEW))
  schema=json.loads(out(['docker','exec','-i','-w','/app/backend',NEW,'python','-'],input=(P/'schema_guard.py').read_text()))
  save('schema-plan.json',schema)
  run(['docker','exec','-w','/app/backend',NEW,'python','manage.py','makemigrations','--check','--dry-run'],timeout=90)
  safety();save('drift-before-migration.json',verify(BEFORE));save('backup-verification.json',backup_receipt())
  result=out(['docker','exec','-w','/app/backend',NEW,'python','manage.py','migrate','talent','0082_admin_job_publication','--noinput'],timeout=120)
  (P/'migration.log').write_text(result);schema_applied=True
  run(['docker','exec','-w','/app/backend',NEW,'python','manage.py','migrate','--check'],timeout=90)
  check=acceptance(NEW)
  assert check['managed_jobs']==0 and check['audit_events']==0,'Unexpected pre-existing managed job records'
  assert_preserved(protected,data_snapshot(NEW))
  save('read-only-acceptance-before.json',check)
  print('ADDITIVE_SCHEMA_AND_PRIVATE_ACCEPTANCE_PASS',flush=True)
  after=copy.deepcopy(BEFORE);after['source_revision']=REV
  after['backend_hashes']=api_hashes;after['all_frontend_public_hashes']=expected_assets
  replacements={OLD:(NEW,api_image),FOLD:(FNEW,front_image)}
  for entry in after['containers']:
   if entry['name'].lstrip('/') in replacements:
    new_name,image=replacements[entry['name'].lstrip('/')]
    entry.update(name='/'+new_name,image_reference=image,image_id=image)
  after['active_api']=role_pin(row,api_hashes);after['active_api']['gateway_upstream']=SERVICE
  after['active_frontend']={'name':FNEW,'image_id':front_image,'gateway_upstream':FSERVICE}
  after['job_publishing_rollback_api']=copy.deepcopy(BEFORE['active_api'])
  after['job_publishing_rollback_frontend']=copy.deepcopy(BEFORE['active_frontend'])
  after['compose_sha256']=sha(proposed_c);after['gateway_sha256']=sha(proposed_g)
  after['current_database_migration_leaf']='0082_admin_job_publication'
  after['release']='enter-job-publishing-20261220-r1'
  after['job_publishing_release']={'source_revision':REV,'evidence_directory':str(P),'migration':'0082_admin_job_publication','original_jobs':54,'job_posts_by_deployment':0,'emails_sent_by_deployment':0,'workers_and_prior_services_unchanged':True,'existing_application_rows_preserved':True,'retained_previous_public_assets':True,'schema_retained_on_rollback':True}
  # The expected state is committed to disk BEFORE any live traffic changes.
  save('expected-after.json',after)
  validate_gateway(proposed_g);safety();public();save('drift-immediately-before.json',verify(BEFORE));same_originals(identities,names)
  assert C.read_bytes()==before_c and G.read_bytes()==before_g
  tx=GatewayFile(G,before_g,proposed_g,P/'gateway-transaction', lambda: require_container(NEW))
  pending=C.with_name(C.name+'.job-publishing.pending');pending.write_bytes(proposed_c);os.chmod(pending,0o600);os.replace(pending,C);published=True
  tx.apply();assert out(['docker','exec',EDGE,'cat','/etc/caddy/Caddyfile']).encode().strip()==proposed_g.strip()
  reload(proposed_g);require_public()
  for _ in range(6):
   public()
   with urllib.request.urlopen('https://enter.careers/',timeout=15) as r:assert sha(r.read())==built_assets['index.html']
   with urllib.request.urlopen('https://enter.careers/api/v1/opportunities/published/',timeout=15) as r:assert isinstance(json.loads(r.read())['jobs'],list)
   assert inspect(NEW)['State']['Health']['Status']=='healthy'
   time.sleep(2)
  final=data_snapshot(NEW);assert_preserved(protected,final)
  save('business-data-after.private.json',final)
  save('read-only-acceptance-after.json',acceptance(NEW));save('drift-after.json',verify(after));same_originals(identities,names)
  summary={'status':'deployed-and-verified','source_revision':REV,'api_image':api_image,'frontend_image':front_image,'original_source_jobs':54,'existing_career_applications_preserved':len(protected['CareerApplication']),'existing_opportunity_applications_preserved':len(protected['OpportunityApplication']),'existing_candidate_ownerships_preserved':len(protected['candidate_ownership']),'migration':'0082_admin_job_publication','prior_services_and_workers_retained':True,'jobs_published_by_deployment':0,'emails_sent':0,'public_health':'PASS','verified_at_utc':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()}
  save('result.json',summary);print(json.dumps(summary),flush=True)
 except BaseException:
  if tx is not None:tx.restore();reload(before_g)
  if published:
   assert C.read_bytes()==proposed_c
   pending=C.with_name(C.name+'.job-publishing.rollback');pending.write_bytes(before_c);os.chmod(pending,0o600);os.replace(pending,C)
  public();save('rollback-verification.json',verify(BEFORE))
  print('ORIGINAL_TRAFFIC_PRESERVED_OR_RESTORED; ADDITIVE_SCHEMA_RETAINED='+str(schema_applied),flush=True)
  raise

if __name__=='__main__':main()
