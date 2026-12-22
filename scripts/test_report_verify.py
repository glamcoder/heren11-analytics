"""Archive identity rules: a report that contradicts its own metadata is never published."""
import json
import tempfile
import unittest
from pathlib import Path

from report_verify import verify_match, verify_week


class MatchArchiveTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "match-reviews/2026-27/123"
        self.folder.mkdir(parents=True)
        recording = {"manifest.json": "b" * 64}
        self.metrics = {"match_id": "123", "season": "2026-27", "match_date": "2026-12-04", "source_revision": "a" * 40,
                        "recording_sha256": recording, "opponent": "Opponent", "official_result": [1, 3], "home": True,
                        "logged_rallies": 41, "expected_rallies": 170, "analytical_eligibility": {"season_rate_aggregation": False}}
        self.meta = {"match_id": "123", "source_revision": "a" * 40, "recording_sha256": recording, "publication_scope": "team_only"}
        self.files = {"metrics.json": self.metrics, "report.html": None}

    def verify(self):
        (self.folder / "metrics.json").write_text(json.dumps(self.metrics), encoding="utf-8")
        if "report.html" in self.files:
            (self.folder / "report.html").write_text("<html>Review</html>", encoding="utf-8")
        return verify_match(self.folder, self.meta)

    def test_a_consistent_archive_passes(self):
        self.assertEqual(self.verify()["match_id"], "123")

    def test_missing_source_is_rejected(self):
        del self.files["report.html"]
        with self.assertRaisesRegex(ValueError, "Missing archived"):
            self.verify()

    def test_private_scope_is_rejected(self):
        self.meta["publication_scope"] = "private"
        with self.assertRaisesRegex(ValueError, "publication scope"):
            self.verify()

    def test_wrong_identity_or_source_is_rejected(self):
        self.metrics["match_id"] = "456"
        with self.assertRaisesRegex(ValueError, "identity"):
            self.verify()
        self.metrics.update(match_id="123", source_revision="c" * 40)
        with self.assertRaisesRegex(ValueError, "source mismatch"):
            self.verify()


class WeekArchiveTest(unittest.TestCase):
    def test_week_and_cutoff_must_match_the_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "reports/2026-27/2026-W50"
            folder.mkdir(parents=True)
            (folder / "report.html").write_text("<html>Week</html>", encoding="utf-8")
            meta = {"week": "2026-W50", "source_revision": "a" * 40}

            def save(cutoff):
                (folder / "metrics.json").write_text(json.dumps({"source_revision": "a" * 40, "cutoff_exclusive": cutoff}), encoding="utf-8")
            save("2026-12-07")
            verify_week(folder, meta)
            with self.assertRaisesRegex(ValueError, "Week mismatch"):
                verify_week(folder, {**meta, "week": "2026-W51"})
            save("2026-12-14")
            with self.assertRaisesRegex(ValueError, "Cutoff mismatch"):
                verify_week(folder, meta)


if __name__ == "__main__":
    unittest.main()
