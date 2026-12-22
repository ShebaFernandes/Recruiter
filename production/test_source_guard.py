"""Regression checks for source, legal text and approval-record drift."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class SourceGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copy2(Path(__file__).with_name('check_source.py'), self.root)
        source = self.root / 'source'
        self.catalog = source / 'backend/talent/data/public_opportunities.json'
        contract = source / 'frontend/catalog/restoration-contract.json'
        publication = contract.with_name('opportunity-publication.json')
        self.ui = source / 'frontend/src/Opportunities.tsx'
        for file in [self.catalog, contract, publication, self.ui]:
            file.parent.mkdir(parents=True, exist_ok=True)
        roles = [{'id': 'example', 'title': 'Reviewed role'}]
        self.catalog.write_text(json.dumps(roles))
        contract.write_text(json.dumps(roles))
        publication.write_text(json.dumps({'opportunities': {
            'example': {'approved': True, 'published': True}}}))
        self.ui.write_text('Reviewed newer page behavior')
        deploy = source / 'deploy'
        deploy.mkdir()
        self.policy = deploy / 'PRIVACY_POLICY_PUBLICATION.txt'
        self.policy.write_text('Document identifier: synthetic-v1\nPUBLICATION STATUS: APPROVED\n'
                               'PROPOSED PUBLIC COPY\nSynthetic privacy policy\n'
                               'END OF PROPOSED PUBLIC COPY\n')
        self.terms = deploy / 'TERMS_PUBLICATION.txt'
        self.terms.write_text('Document identifier: synthetic-terms-v1\n'
                              'PUBLICATION STATUS: APPROVED\nPROPOSED PUBLIC COPY\n'
                              'Synthetic terms\nEND OF PROPOSED PUBLIC COPY\n')
        (deploy / 'LEGAL_RELEASE.json').write_text(json.dumps({
            'schema': 1, 'documents': {'privacy': {
                'version': 'synthetic-v1',
                'sha256': hashlib.sha256(b'Synthetic privacy policy\n').hexdigest(),
            }, 'terms': {
                'version': 'synthetic-terms-v1',
                'sha256': hashlib.sha256(b'Synthetic terms\n').hexdigest(),
            }},
        }))
        self.approval = source / 'review/synthetic-approval.json'
        self.approval.parent.mkdir()
        self.approval.write_text('{"decision":"approved"}')
        self.management = source / 'review/synthetic-management.json'
        self.management.write_text('{"decision":"approved","release_authorization":false}')
        (deploy / 'APPROVAL_REGISTRY.json').write_text(json.dumps({
            'schema': 1, 'approved': {'google_candidate_registration': [{
                'approval_file': 'review/synthetic-approval.json',
                'approval_file_sha256': hashlib.sha256(self.approval.read_bytes()).hexdigest(),
                'documents': {
                    'privacy': {
                        'version': 'synthetic-v1',
                        'sha256': hashlib.sha256(b'Synthetic privacy policy\n').hexdigest(),
                    },
                    'terms': {'version': 'synthetic-terms-v1',
                              'sha256': hashlib.sha256(b'Synthetic terms\n').hexdigest()},
                },
            }]},
            'management_decisions': [{
                'decision_file': 'review/synthetic-management.json',
                'decision_file_sha256': hashlib.sha256(self.management.read_bytes()).hexdigest(),
                'release_authorization': False,
            }],
        }))
        self.assertEqual(self.run_guard('--record-reviewed', 'synthetic-test').returncode, 0)

    def run_guard(self, *args):
        return subprocess.run([sys.executable, str(self.root / 'check_source.py'), *args],
                              capture_output=True, text=True)

    def test_older_job_catalog_is_rejected(self):
        self.catalog.write_text(json.dumps([{'id': 'example', 'title': 'Old role'}]))
        self.assertNotEqual(self.run_guard().returncode, 0)

    def test_overwriting_newer_page_behavior_is_rejected(self):
        self.ui.write_text('Older page without newer features')
        self.assertNotEqual(self.run_guard().returncode, 0)

    def test_installed_python_dependencies_are_not_application_source(self):
        dependency = self.root / 'source/.venv/lib/dependency.py'
        dependency.parent.mkdir(parents=True)
        dependency.write_text('Installed dependency')
        self.assertEqual(self.run_guard().returncode, 0)

    def test_reviewed_source_passes(self):
        self.assertEqual(self.run_guard().returncode, 0)

    def test_relabelled_policy_hash_is_rejected_even_if_source_manifest_is_updated(self):
        self.policy.write_text(self.policy.read_text().replace('Synthetic privacy policy',
                                                               'Unapproved new privacy policy'))
        self.assertNotEqual(self.run_guard('--record-reviewed', 'unapproved-change').returncode, 0)

    def test_relabelled_terms_hash_is_rejected_even_if_source_manifest_is_updated(self):
        self.terms.write_text(self.terms.read_text().replace('Synthetic terms',
                                                           'Unapproved new terms'))
        self.assertNotEqual(self.run_guard('--record-reviewed', 'unapproved-change').returncode, 0)

    def test_mutated_approval_is_rejected_even_if_source_manifest_is_updated(self):
        self.approval.write_text('{"decision":"approved","changed":true}')
        self.assertNotEqual(self.run_guard('--record-reviewed', 'unapproved-change').returncode, 0)

    def test_mutated_management_decision_is_rejected(self):
        self.management.write_text('{"decision":"approved","changed":true}')
        self.assertNotEqual(self.run_guard('--record-reviewed', 'unapproved-change').returncode, 0)

    def test_future_policy_with_no_matching_registration_approval_is_rejected(self):
        changed = 'Unapproved future privacy policy\n'
        self.policy.write_text(self.policy.read_text().replace('Synthetic privacy policy',
                                                               changed.strip()))
        release_file = self.root / 'source/deploy/LEGAL_RELEASE.json'
        release = json.loads(release_file.read_text())
        release['documents']['privacy'] = {
            'version': 'synthetic-v2',
            'sha256': hashlib.sha256(changed.encode()).hexdigest(),
        }
        release_file.write_text(json.dumps(release))
        self.policy.write_text(self.policy.read_text().replace('synthetic-v1', 'synthetic-v2'))
        result = self.run_guard('--record-reviewed', 'unapproved-future-policy')
        self.assertNotEqual(result.returncode, 0)


if __name__ == '__main__':
    unittest.main()
