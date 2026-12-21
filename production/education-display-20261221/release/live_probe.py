
import hashlib,json,subprocess,sys,datetime
p=json.load(sys.stdin)
f=p['frontend_name'];b=p['api_name']
rows=json.loads(subprocess.check_output(['docker','inspect',f,b]))
images={x['Name']:x['Image'] for x in rows}
lines=subprocess.check_output(['docker','exec',f,'sh','-c',"find /usr/share/nginx/html -type f -exec sha256sum {} \\;"],text=True).splitlines()
front={line.split(None,1)[1].removeprefix('/usr/share/nginx/html/'):line.split()[0] for line in lines}
code="import json,hashlib;from pathlib import Path;p=json.loads(input());print(json.dumps({k:hashlib.sha256((Path('/app/backend')/k).read_bytes()).hexdigest() if (Path('/app/backend')/k).is_file() else None for k in p}))"
back=json.loads(subprocess.check_output(['docker','exec','-i',b,'python','-c',code],input=json.dumps(p['backend_files']).encode()))
catalog=json.loads(subprocess.check_output(['docker','exec',b,'cat','/app/backend/talent/data/public_opportunities.json']))
config=open('/opt/enter/Recruiter/compose.mumbai-test.json','rb').read()
backup_hash=hashlib.sha256(open('/var/lib/enter-mumbai-production-prep/ops/backup_safe.py','rb').read()).hexdigest()
worker=None
if p.get('resume_worker'):
 w=p['resume_worker'];info=json.loads(subprocess.check_output(['docker','inspect',w['name']]))[0]
 hashes=json.loads(subprocess.check_output(['docker','exec','-i',w['name'],'python','-c',code],input=json.dumps(list(w['hashes'])).encode()))
 worker={'image_id':info['Image'],'hashes':hashes}
job_worker=None
if p.get('job_alert_worker'):
 w=p['job_alert_worker'];info=json.loads(subprocess.check_output(['docker','inspect',w['name']]))[0]
 hashes=json.loads(subprocess.check_output(['docker','exec','-i',w['name'],'python','-c',code],input=json.dumps(list(w['hashes'])).encode()))
 resources={k:info['HostConfig'].get(k) for k in w['resources']}
 job_worker={'image_id':info['Image'],'hashes':hashes,'resources':resources,'healthcheck':info['Config'].get('Healthcheck')}
gateway_bytes=open('/var/lib/enter-mumbai-final-cutover-20261120/Caddyfile.production','rb').read()
gateway_hash=hashlib.sha256(gateway_bytes).hexdigest()
standby=None
if p.get('standby_api'):
 w=p['standby_api'];info=json.loads(subprocess.check_output(['docker','inspect',w['name']]))[0]
 hashes=json.loads(subprocess.check_output(['docker','exec','-i',w['name'],'python','-c',code],input=json.dumps(list(w['hashes'])).encode()))
 standby={'image_id':info['Image'],'hashes':hashes,'resources':{k:info['HostConfig'].get(k) for k in w['resources']},'healthcheck':info['Config'].get('Healthcheck'),'healthy':info['State']['Running'] and info['State'].get('Health',{}).get('Status')=='healthy'}
backend_routes=[line.strip().split()[1].split(':')[0] for line in gateway_bytes.decode().splitlines() if line.strip().startswith('reverse_proxy ') and line.strip().endswith(':8000')]
monitoring_hashes=None
active_api_policy=None
if p.get('active_api'):
 role=p['active_api'];info=rows[1]
 active_api_policy={'image_id':info['Image'],'resources':{k:info['HostConfig'].get(k) for k in role['resources']},'healthcheck':info['Config'].get('Healthcheck')}
 monitoring_hashes={key:hashlib.sha256(open(path,'rb').read()).hexdigest() for key,path in [
 ('ops_environment_sha256','/var/lib/enter-mumbai-production-prep/ops.env'),
 ('monitor_source_sha256','/var/lib/enter-mumbai-production-prep/ops/monitor_safe.py'),
 ('backup_source_sha256','/var/lib/enter-mumbai-production-prep/ops/backup_safe.py')]}
api_healthy=rows[1]['State']['Running'] and rows[1]['State'].get('Health',{}).get('Status')=='healthy'
print(json.dumps({'gateway_sha256':gateway_hash,'gateway_backend_routes':backend_routes,'api_healthy':api_healthy,'standby_api':standby,'monitoring_hashes':monitoring_hashes,'active_api_policy':active_api_policy,'resume_worker':worker,'job_alert_worker':job_worker,'checked_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'images':images,'frontend_hashes':front,'backend_hashes':back,'catalog':catalog,'backup_verifier_sha256':backup_hash,'compose_sha256':hashlib.sha256(config).hexdigest()}))
