"""The standard production verification/build entry point. No activation action exists."""
import argparse
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'source'


def run(args, cwd=ROOT, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['check', 'build', 'verify', 'check-live'])
    args = parser.parse_args()
    run(['python3', 'check_source.py'])
    if args.action == 'check-live':
        run(['python3', 'check_live.py'])
        return
    if args.action == 'check':
        return
    front = SOURCE / 'frontend'
    if args.action == 'verify':
        run(['npm', 'run', 'test'], front)
        run(['npm', 'run', 'lint'], front)
        assert os.environ.get('DATABASE_URL'), 'Set an explicit disposable test DATABASE_URL'
        uv = shutil.which('uv') or str(Path.home() / '.local/bin/uv')
        run([uv, 'run', '--frozen', 'pytest', '-q'], SOURCE)
    env = dict(os.environ, VITE_CANDIDATE_ONLY='true',
               VITE_LEGAL_CONTENT_APPROVED='true', VITE_API_URL='/api/v1')
    run(['npm', 'run', 'build'], front, env)
    run(['node', 'scripts/check-built-assets.mjs'], front)


if __name__ == '__main__':
    main()
