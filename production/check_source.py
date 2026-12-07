"""Check the reviewed production tree. Never reads secrets or deploys services."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'source'
MANIFEST = ROOT / 'source-manifest.json'


def fingerprints():
    ignored = {'.venv', 'node_modules', 'dist', '__pycache__', '.pytest_cache', '.ruff_cache'}
    result = {}
    for path in SOURCE.rglob('*'):
        if not path.is_file() or any(p in ignored for p in path.relative_to(SOURCE).parts):
            continue
        if path.name.startswith('.env') or path.suffix in {'.pyc', '.tsbuildinfo'}:
            continue
        result[str(path.relative_to(SOURCE))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--record-reviewed', metavar='REVIEW_REFERENCE')
    args = parser.parse_args()
    catalog = json.loads((SOURCE / 'backend/talent/data/public_opportunities.json').read_text())
    contract = json.loads((SOURCE / 'frontend/catalog/restoration-contract.json').read_text())
    assert catalog == contract, 'Production catalog differs from the reviewed job contract'
    assert len({r['id'] for r in catalog}) == len(catalog), 'Duplicate job IDs'
    publication = json.loads((SOURCE / 'frontend/catalog/opportunity-publication.json').read_text())
    assert all(publication['opportunities'][r['id']]['approved'] and
               publication['opportunities'][r['id']]['published'] for r in catalog)
    current = fingerprints()
    if args.record_reviewed:
        MANIFEST.write_text(json.dumps({'review_reference': args.record_reviewed,
                                       'deployed_baseline': 'merged-opportunities-20261207-r5',
                                       'source_files': current}, indent=2) + '\n')
    approved = json.loads(MANIFEST.read_text())['source_files']
    changed = sorted(k for k in current.keys() | approved.keys()
                     if current.get(k) != approved.get(k))
    assert not changed, 'Production source changed without review: ' + ', '.join(changed[:12])
    print(f'PASS: {len(catalog)} reviewed jobs; {len(current)} canonical source files')


if __name__ == '__main__':
    main()
