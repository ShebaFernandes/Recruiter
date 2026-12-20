"""Read-only production drift gate; never deploys or changes production files."""
import argparse
import hashlib
import json
import shlex
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('--establish-config-digest', action='store_true')
args = parser.parse_args()
expected = json.loads((root / 'live-baseline.json').read_text())
sys.path.insert(0, str(root / 'acceptance'))
from active_api_contract import api_target, frontend_target
from api_baseline_contract import active_checks
active_api_name = api_target(expected)
remote = r'''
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
'''
command = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
           '-o', 'StrictHostKeyChecking=yes',
           '-o', 'UserKnownHostsFile=/Users/enter/.ssh/known_hosts',
           '-i', str(Path.home()/'.ssh/enter-staging-key.pem'), 'ubuntu@15.252.193.91',
           'sudo python3 -c ' + shlex.quote(remote)]
result = subprocess.run(command, input=json.dumps({'frontend_name': frontend_target(expected), 'api_name': active_api_name, 'active_api': expected.get('active_api'), 'standby_api': expected.get('standby_api'), 'backend_files': list(expected['backend_hashes']), 'resume_worker': expected.get('resume_worker'), 'job_alert_worker': expected.get('job_alert_worker')}),
                        text=True, capture_output=True, check=True, timeout=120)
observed = json.loads(result.stdout)
checks = {
    'active_api_healthy': observed['api_healthy'],
    'exact_image_ids': observed['images'] == {x['name']: x['image_id'] for x in expected['containers']},
    'all_public_files': observed['frontend_hashes'] == expected['all_frontend_public_hashes'],
    'all_backend_files': observed['backend_hashes'] == expected['backend_hashes'],
    'all_catalog_records': observed['catalog'] == expected['public_catalog'],
}
if expected.get('resume_worker'):
    checks['resume_worker_image_and_source'] = observed['resume_worker'] == {
        'image_id': expected['resume_worker']['image_id'],
        'hashes': expected['resume_worker']['hashes'],
    }
if expected.get('job_alert_worker'):
    role = expected['job_alert_worker']
    checks['job_alert_worker_image_source_and_limits'] = observed['job_alert_worker'] == {
        key: role[key] for key in ['image_id', 'hashes', 'resources', 'healthcheck']
    }
checks.update(active_checks(expected, observed))
if 'compose_sha256' in expected:
    checks['compose_configuration'] = observed['compose_sha256'] == expected['compose_sha256']
if 'gateway_sha256' in expected:
    checks['workspace_gateway'] = observed['gateway_sha256'] == expected['gateway_sha256']
checks['backup_verifier'] = observed['backup_verifier_sha256'] == expected['backup_verifier_sha256']
assert all(checks.values()), 'Production drift: ' + json.dumps(checks)
if args.establish_config_digest:
    assert 'compose_sha256' not in expected, 'An established baseline must never be silently reset'
    expected['compose_sha256'] = observed['compose_sha256']
    (root / 'live-baseline.json').write_text(json.dumps(expected, indent=2) + '\n')
summary = {'status': 'PASS', 'checked_at_utc': observed['checked_at_utc'], 'checks': checks,
           'compose_sha256': observed['compose_sha256'], 'production_writes': False}
(root / '.last-live-check.json').write_text(json.dumps(summary, indent=2) + '\n')
print(json.dumps(summary, indent=2))
