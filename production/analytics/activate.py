"""Reviewed one-release activation. Requires explicit user deployment authorization."""
import ast
import copy
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request

RELEASE = Path('/var/lib/enter-ga4-20261209-r1')
SOURCE = RELEASE / 'source'
COMPOSE = Path('/opt/enter/Recruiter/compose.mumbai-test.json')
POINTER = Path('/var/lib/enter-merged-opportunities-current.json')
FRONT = 'enter-mumbai-test-frontend-candidate-release-1'
BACK = 'enter-mumbai-test-backend-candidate-release-1'
REVISION = '41c7cc12ee2dfa18d106af8996b9d10a85d7cdba'
os.umask(0o077)


def run(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def output(args, **kwargs):
    return subprocess.check_output(args, text=True, **kwargs)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


expected = json.loads((SOURCE / 'production/live-baseline.json').read_text())
module = ast.parse((SOURCE / 'production/check_live.py').read_text())
remote = next(ast.literal_eval(node.value) for node in module.body
              if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'remote'
              for t in node.targets))


def observe(keys):
    return json.loads(output([sys.executable, '-c', remote],
                            input=json.dumps({'backend_files': keys, 'resume_worker': expected.get('resume_worker')})))


def drift():
    observed = observe(list(expected['backend_hashes']))
    checks = {
        'images': observed['images'] == {x['name']: x['image_id'] for x in expected['containers']},
        'public_files': observed['frontend_hashes'] == expected['all_frontend_public_hashes'],
        'backend_files': observed['backend_hashes'] == expected['backend_hashes'],
        'catalog': observed['catalog'] == expected['public_catalog'],
        'compose': observed['compose_sha256'] == expected['compose_sha256'],
        'backup_verifier': observed['backup_verifier_sha256'] == expected['backup_verifier_sha256'],
    }
    if expected.get('resume_worker'):
        checks['resume_worker'] = observed['resume_worker'] == {
            'image_id': expected['resume_worker']['image_id'],
            'hashes': expected['resume_worker']['hashes'],
        }
    assert all(checks.values()), 'STOP: drift ' + json.dumps(checks)
    print('DRIFT_PASS', flush=True)


def identities():
    containers=json.loads(output(['docker','inspect',FRONT,BACK,
        'enter-mumbai-test-worker-resume-name-1','enter-mumbai-test-db-1',
        'enter-mumbai-test-edge-1','enter-mumbai-test-scanner-1']))
    return {x['Name']: {'id':x['Id'],'started':x['State']['StartedAt']} for x in containers}


def compose_up():
    run(['docker','compose','-p','enter-mumbai-test','-f',str(COMPOSE),'up','-d',
         '--no-deps','backend-candidate-release','frontend-candidate-release'],
        stdout=subprocess.DEVNULL)


def ready():
    for _ in range(70):
        state=json.loads(output(['docker','inspect',BACK]))[0]['State']
        if state.get('Health',{}).get('Status')=='healthy':
            break
        time.sleep(2)
    else:
        raise RuntimeError('Backend did not become healthy')
    for path in ['/api/v1/health/ready/','/api/v1/auth/google/config/','/opportunities']:
        with urllib.request.urlopen('https://enter.careers'+path, timeout=20) as response:
            assert response.status==200
            if path.endswith('google/config/'):
                assert json.load(response)['enabled'] is True
    with urllib.request.urlopen('https://enter.careers/admin/website-analytics/',timeout=20) as response:
        assert '/admin/login/' in response.url
    with urllib.request.urlopen('https://enter.careers/',timeout=20) as response:
        csp=response.headers.get('Content-Security-Policy','')
        assert 'https://www.googletagmanager.com' in csp
        assert 'https://www.google-analytics.com' in csp


if __name__ == '__main__':
    lock=open('/run/lock/enter-candidate-deploy.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    print('DEPLOY_LOCK_ACQUIRED',flush=True)
    drift()
    run([sys.executable,str(SOURCE/'production/check_source.py')])
    # No secrets are printed. The established verifier performs encrypted off-host
    # backup, readback/checksum and an isolated restore, preserving live containers.
    with (RELEASE/'backup.log').open('w') as log:
        run(['/bin/bash','-c','set -a; source /var/lib/enter-mumbai-production-prep/ops.env; '
             'set +a; exec /bin/bash /var/lib/enter-mumbai-production-prep/ops/backup.sh'],
            stdout=log,stderr=subprocess.STDOUT,timeout=900)
    lines=(RELEASE/'backup.log').read_text().splitlines()
    backup=json.loads(next(line for line in reversed(lines) if line.startswith('{')))
    assert backup['backup']=='PASS' and backup['restore']=='PASS'
    assert backup['live_containers_unchanged'] is True
    print('BACKUP_READBACK_ISOLATED_RESTORE_PASS',flush=True)
    before=identities()
    original=COMPOSE.read_bytes()
    (RELEASE/'compose.rollback.json').write_bytes(original)
    (RELEASE/'source-pointer.previous.json').write_bytes(POINTER.read_bytes())
    config=json.loads(original)
    next_config=copy.deepcopy(config)
    next_config['services']['backend-candidate-release']['image']='enter-backend:ga4-20261209-r1'
    next_config['services']['frontend-candidate-release']['image']='enter-frontend:ga4-20261209-r1'
    backend=next_config['services']['backend-candidate-release']
    backend.setdefault('environment',{}).update({
        'ENTER_ANALYTICS_ENABLED':'true',
        'GOOGLE_APPLICATION_CREDENTIALS':'/run/enter-analytics/aws-external-account.json',
    })
    config_path=RELEASE/'aws-external-account.json'
    shutil.copyfile('/tmp/enter-analytics-external-account.json', config_path)
    config_path.chmod(0o644)
    backend.setdefault('volumes',[]).append({'type':'bind','source':str(config_path),
        'target':'/run/enter-analytics/aws-external-account.json','read_only':True})
    # Verify all other service configuration stays byte-for-byte equivalent as data.
    control=copy.deepcopy(next_config)
    for name in ['backend-candidate-release','frontend-candidate-release']:
        control['services'][name]=config['services'][name]
    assert control==config
    (RELEASE/'compose.next.json').write_text(json.dumps(next_config,indent=2)+'\n')
    run(['docker','compose','-p','enter-mumbai-test','-f',str(RELEASE/'compose.next.json'),
         'config','--quiet'],cwd=COMPOSE.parent)
    drift()
    try:
        COMPOSE.write_text(json.dumps(next_config,indent=2)+'\n')
        compose_up()
        ready()
        # Read all report groups through the final production settings and identity.
        check="import django;django.setup();from talent.website_analytics import traffic,google_report; r=traffic('2026-12-01','2026-12-09');assert r['state'] in ['live','cached'],r['state'];assert len(r['reports'])==6;assert google_report('runRealtimeReport',{'metrics':[{'name':'activeUsers'}]})['kind']=='analyticsData#runRealtimeReport';print('PRODUCTION_ANALYTICS_REPORTS_PASS')"
        run(['docker','exec','-e','DJANGO_SETTINGS_MODULE=config.settings',BACK,'python','-c',check],timeout=120)
        after=identities()
        assert all(after[k]==v for k,v in before.items() if k not in ['/'+FRONT,'/'+BACK])
        manifest=json.loads((SOURCE/'production/source-manifest.json').read_text())['source_files']
        keys=sorted(k.removeprefix('backend/') for k in manifest if k.startswith('backend/'))
        observed=observe(keys)
        baseline=copy.deepcopy(expected)
        baseline.update({'checked_at_utc':observed['checked_at_utc'],
            'containers':[{'name':'/'+name,'image_reference':next_config['services'][service]['image'],
                'image_id':observed['images']['/'+name]} for name,service in [
                    (FRONT,'frontend-candidate-release'),(BACK,'backend-candidate-release')]],
            'all_frontend_public_hashes':observed['frontend_hashes'],
            'backend_hashes':observed['backend_hashes'],'public_catalog':observed['catalog'],
            'compose_sha256':observed['compose_sha256'],
            'backup_verifier_sha256':observed['backup_verifier_sha256'],
            'analytics_keyless_verified':True,'source_revision':REVISION,
            'only_intended_configuration_images_changed':False,
            'analytics_environment_and_readonly_mount_added':True})
        assert baseline['public_catalog']==expected['public_catalog']
        (RELEASE/'current-baseline.json').write_text(json.dumps(baseline,indent=2)+'\n')
        pointer=json.loads((RELEASE/'source-pointer.previous.json').read_text())
        shutil.copyfile('/tmp/enter-ga4-release.tar.gz',RELEASE/'canonical-source.tar.gz')
        pointer.update({'release':RELEASE.name,'images':{
            **pointer.get('images',{}),'front':observed['images']['/'+FRONT],'back':observed['images']['/'+BACK]},
            'source_archive':str(RELEASE/'canonical-source.tar.gz'),
            'source_sha256':digest(RELEASE/'canonical-source.tar.gz'),
            'current_baseline':str(RELEASE/'current-baseline.json'),
            'canonical_source_commit':REVISION,'analytics':'Consent-gated GA4 and keyless admin reports'})
        POINTER.write_text(json.dumps(pointer,indent=2)+'\n')
        (RELEASE/'result.json').write_text(json.dumps({'status':'PASS','source_revision':REVISION,
            'backup_restore':'PASS','analytics_reports':'PASS','other_containers_unchanged':True,
            'catalog_count':len(observed['catalog'])},indent=2)+'\n')
        print('ACTIVATION_PASS',flush=True)
    except Exception:
        COMPOSE.write_bytes(original)
        compose_up()
        POINTER.write_bytes((RELEASE/'source-pointer.previous.json').read_bytes())
        print('ROLLED_BACK_TO_PREVIOUS_IMAGES_AND_CONFIG',flush=True)
        raise
