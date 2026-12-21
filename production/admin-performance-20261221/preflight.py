"""Read-only Mumbai readiness checks. This command cannot activate a release."""
import json
import shlex
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
baseline = json.loads((ROOT / 'production/live-baseline.json').read_text())
remote = r'''
import datetime, fcntl, json, shutil, subprocess, sys
from pathlib import Path
p = json.load(sys.stdin)
def out(args):
    return subprocess.check_output(args, text=True, timeout=45).strip()
lock = open('/run/lock/enter-candidate-deploy.lock', 'r')
fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
free = shutil.disk_usage('/').free
available = int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))) * 1024
assert free > 5 * 1024**3, 'disk gate'
assert available > 1280 * 1024**2, 'memory gate'
rows = json.loads(out(['docker', 'inspect', *p['services']]))
assert all(row['State']['Running'] and row['State'].get('Health', {}).get('Status', 'healthy') == 'healthy' for row in rows), 'service health gate'
for image in p['images']:
    out(['docker', 'image', 'inspect', '--format', '{{.Id}}', image])
finished = out(['systemctl', 'show', 'enter-backup.service', '-p', 'ExecMainExitTimestamp', '--value'])
completed = datetime.datetime.strptime(finished, '%a %Y-%m-%d %H:%M:%S %Z').replace(tzinfo=datetime.timezone.utc)
now = datetime.datetime.now(datetime.timezone.utc)
assert 0 <= (now-completed).total_seconds() < 7200, 'backup freshness gate'
assert out(['systemctl', 'show', 'enter-backup.service', '-p', 'Result', '--value']) == 'success'
journal = out(['journalctl', '-u', 'enter-backup.service', '-n', '15', '--no-pager'])
assert '"backup": "PASS"' in journal and '"restore": "PASS"' in journal, 'backup readback/restore receipt gate'
print(json.dumps({'status':'PASS', 'checked_at_utc':now.isoformat(), 'deployment_lock_available':True, 'disk_above_5_gib':True, 'memory_above_1280_mib':True, 'required_services_healthy':True, 'rollback_images_retained':True, 'backup_readback':'PASS', 'isolated_restore':'PASS', 'backup_completed_at_utc':completed.isoformat(), 'production_writes':False, 'activation_performed':False}))
'''
payload = {
    'services': [
        baseline['active_api']['name'], baseline['standby_api']['name'],
        baseline['resume_worker']['name'], baseline['job_alert_worker']['name'],
        'enter-mumbai-test-db-1', 'enter-mumbai-test-scanner-1',
    ],
    'images': [row['image_id'] for row in baseline['containers']],
}
result = subprocess.run([
    'ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
    '-o', 'StrictHostKeyChecking=yes',
    '-o', 'UserKnownHostsFile=/Users/enter/.ssh/known_hosts',
    '-i', str(Path.home()/'.ssh/enter-staging-key.pem'), 'ubuntu@15.252.193.91',
    'sudo python3 -c ' + shlex.quote(remote),
], input=json.dumps(payload), text=True, capture_output=True, timeout=90)
if result.returncode:
    raise SystemExit(result.stderr)
print(json.dumps(json.loads(result.stdout), indent=2))
