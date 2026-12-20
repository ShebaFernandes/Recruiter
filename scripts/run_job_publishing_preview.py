"""Use the current preview's safe settings, with this release's own isolated local DB."""
import argparse
import runpy
import subprocess
from pathlib import Path

RELEASE = Path(__file__).resolve().parents[1]
ROOT = RELEASE.parent
SOURCE = RELEASE / 'production/source'
PYTHON = ROOT / '.hybrid-production-prep/production/source/.venv/bin/python'
env = runpy.run_path(str(ROOT / 'scripts/run_current_preview.py'))['environment']()
env['DATABASE_URL'] = 'postgresql://enter:enter@127.0.0.1:5433/enter_jobs_preview'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('service', choices=['backend','frontend','migrate','check'])
args = parser.parse_args()
if args.service == 'frontend':
    command = ['npm','run','dev','--','--host','127.0.0.1','--port','5174','--strictPort']
    cwd = SOURCE / 'frontend'
else:
    tail = {'backend':['runserver','127.0.0.1:8010','--noreload'],
            'migrate':['migrate','--noinput'], 'check':['check']}[args.service]
    command = [str(PYTHON), str(SOURCE/'backend/manage.py'), *tail]
    cwd = ROOT
raise SystemExit(subprocess.call(command,cwd=cwd,env=env))
