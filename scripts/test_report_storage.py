import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import finalize_archive as fa
import report_storage as storage
from test_finalize_archive import Base


class ReportStorageTests(Base):
    def test_numeric_round_trip_and_materialization(self):
        sections = {"editorial": b"{}", "metrics": b'{"precise": 0.1234567890123456789, "integer": 1}',
                    "metadata": b'{}'}
        raw = storage.combine(sections)
        self.assertIn(b'0.1234567890123456789', storage.section_bytes(raw)['metrics'])
        doc = self.root / storage.document_path(self.week.relative_to(self.root))
        doc.parent.mkdir(parents=True)
        doc.write_bytes(raw)
        shutil.rmtree(self.week)
        with tempfile.TemporaryDirectory() as tmp:
            storage.materialize(self.root, tmp)
            metrics = Path(tmp) / self.week.relative_to(self.root) / 'metrics.json'
            self.assertIn(b'0.1234567890123456789', metrics.read_bytes())

    def test_exact_migration_and_revised_document_across_git_layouts(self):
        # The editorial payload is minimal here, so isolate storage and provenance
        # from the renderer's separately tested schema.
        with mock.patch.object(fa, 'verify', return_value=None):
            fa.finalize(self.week, self.fields())
            (self.week / 'editorial.json').write_text('{}')
            original = self.commit()
            rel = self.week.relative_to(self.root)
            doc = self.root / storage.document_path(rel)
            doc.parent.mkdir(parents=True)
            sections = {name: (self.week / f'{name}.json').read_bytes() for name in storage.SECTIONS}
            doc.write_bytes(storage.combine(sections))
            shutil.rmtree(self.week)
            migrated = self.commit()
            self.assertEqual(fa.check_pr(self.root, original), 0)
            self.assertEqual(json.loads(fa.commit_file(self.root, rel, original, 'metadata.json')),
                             json.loads(fa.commit_file(self.root, rel, migrated, 'metadata.json')))
            fields = self.fields(editorial_reason='Review', previous_revision=original)
            self.assertEqual(fa.finalize(doc, fields, 'revised'), 'written')
            self.commit()
            self.assertEqual(fa.check_pr(self.root, migrated), 0)
            self.assertEqual(fa.check(doc), 'week')

    def test_migration_with_tampered_metric_rejected(self):
        with mock.patch.object(fa, 'verify', return_value=None):
            fa.finalize(self.week, self.fields())
            (self.week / 'editorial.json').write_text('{}')
            original = self.commit()
            doc = self.root / storage.document_path(self.week.relative_to(self.root))
            doc.parent.mkdir(parents=True)
            sections = {name: (self.week / f'{name}.json').read_bytes() for name in storage.SECTIONS}
            metrics = json.loads(sections['metrics'])
            metrics['teams'] = {}
            sections['metrics'] = json.dumps(metrics).encode()
            doc.write_bytes(storage.combine(sections))
            shutil.rmtree(self.week)
            self.commit()
            with self.assertRaisesRegex(fa.FinalizeError, "requires edition='revised'"):
                fa.check_pr(self.root, original)


if __name__ == '__main__':
    unittest.main()
