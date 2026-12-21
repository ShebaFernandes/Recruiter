"""Use the current preview's safe settings with an isolated candidate-import database."""
import argparse
import os
import runpy
import subprocess
from pathlib import Path

RELEASE = Path(__file__).resolve().parents[1]
ROOT = RELEASE.parent
SOURCE = RELEASE / 'production/source'
PYTHON = ROOT / '.hybrid-production-prep/production/source/.venv/bin/python'
env = runpy.run_path(str(ROOT / 'scripts/run_current_preview.py'))['environment']()
env['DATABASE_URL'] = 'postgresql://enter:enter@127.0.0.1:5433/enter_candidate_import_preview'
env['MEDIA_ROOT'] = str(ROOT / 'tmp/candidate-import-preview-media')
env['CANDIDATE_IMPORT_GOOGLE_CREDENTIALS'] = os.environ.get(
    'CANDIDATE_IMPORT_GOOGLE_CREDENTIALS',
    env.get('CANDIDATE_IMPORT_GOOGLE_CREDENTIALS', ''),
)
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('service', choices=['backend', 'migrate', 'check'])
args = parser.parse_args()
tail = {'backend': ['runserver', '127.0.0.1:8010', '--noreload'],
        'migrate': ['migrate', '--noinput'], 'check': ['check']}[args.service]
raise SystemExit(subprocess.call([str(PYTHON), str(SOURCE/'backend/manage.py'), *tail],
                                cwd=ROOT, env=env))
