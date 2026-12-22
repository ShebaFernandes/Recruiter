"""Check the reviewed production tree. Never reads secrets or deploys services."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'source'
MANIFEST = ROOT / 'source-manifest.json'


def legal_contract():
    """Fail a build if active legal text or recorded approval bytes drift."""
    release = json.loads((SOURCE / 'deploy/LEGAL_RELEASE.json').read_text())
    assert release.get('schema') == 1, 'Unsupported legal release manifest'
    for purpose, filename in [('privacy', 'PRIVACY_POLICY_PUBLICATION.txt'),
                              ('terms', 'TERMS_PUBLICATION.txt')]:
        document = (SOURCE / 'deploy' / filename).read_text()
        lines = document.splitlines(keepends=True)
        assert lines.count('PUBLICATION STATUS: APPROVED\n') == 1, (
            f'Active {purpose} is not approved'
        )
        start = [i for i, line in enumerate(lines) if line.strip() == 'PROPOSED PUBLIC COPY']
        end = [i for i, line in enumerate(lines) if line.strip() == 'END OF PROPOSED PUBLIC COPY']
        assert len(start) == len(end) == 1 and start[0] < end[0], (
            f'{purpose} text is ambiguous'
        )
        text = ''.join(lines[start[0] + 1:end[0]]).strip() + '\n'
        pin = release['documents'][purpose]
        assert f"Document identifier: {pin['version']}" in document.split('PROPOSED PUBLIC COPY')[0]
        assert hashlib.sha256(text.encode()).hexdigest() == pin['sha256'], (
            f'Active {purpose} hash drift'
        )
    for pattern in ('PRIVACY_POLICY*_DRAFT.txt', 'TERMS*_DRAFT.txt'):
        for draft in (SOURCE / 'deploy').glob(pattern):
            assert 'PUBLICATION STATUS: APPROVED' not in draft.read_text(), (
                'Draft marked approved'
            )
    registry = json.loads((SOURCE / 'deploy/APPROVAL_REGISTRY.json').read_text())
    assert registry.get('schema') == 1, 'Unsupported approval registry'
    active_google_approval = False
    for entry in registry['approved']['google_candidate_registration']:
        path = (SOURCE / entry['approval_file']).resolve()
        assert path.is_relative_to(SOURCE.resolve()), 'Approval path outside source'
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry['approval_file_sha256'], (
            'Registered approval file drift'
        )
        if (entry.get('documents', {}).get('privacy') == release['documents']['privacy']
                and entry.get('documents', {}).get('terms') == release['documents']['terms']):
            active_google_approval = True
    assert active_google_approval, 'Active legal release has no matching Google signup approval'
    for entry in registry.get('management_decisions', []):
        path = (SOURCE / entry['decision_file']).resolve()
        assert path.is_relative_to(SOURCE.resolve()), 'Management decision path outside source'
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry['decision_file_sha256'], (
            'Management decision file drift'
        )
        decision = json.loads(path.read_text())
        assert decision.get('decision') == 'approved', 'Unapproved management decision'
        assert entry.get('release_authorization') is False and (
            decision.get('release_authorization') is False
        ), (
            'Conditional management decision cannot authorize activation'
        )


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
    legal_contract()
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
