"""Regression checks for accidental catalog and newer-page replacement."""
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


if __name__ == '__main__':
    unittest.main()
