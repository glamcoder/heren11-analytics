"""Archive identity rules: a report that contradicts its own metadata is never published."""
import json
import tempfile
import unittest
from pathlib import Path

import report_verify
from report_blocks import EditorialError
from report_verify import verify_match, verify_week

REPO = Path(__file__).resolve().parent.parent


class ReportVerifyTest(unittest.TestCase):
    def test_match_and_week_archive_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "match-reviews/2026-27/123"
            folder.mkdir(parents=True)
            recording = {"manifest.json": "b" * 64}
            metrics = {"match_id": "123", "season": "2026-27", "match_date": "2026-12-04", "source_revision": "a" * 40,
                       "recording_sha256": recording, "opponent": "Opponent", "official_result": [1, 3], "home": True,
                       "logged_rallies": 41, "expected_rallies": 170, "analytical_eligibility": {"season_rate_aggregation": False}}
            meta = {"match_id": "123", "source_revision": "a" * 40, "recording_sha256": recording, "publication_scope": "team_only"}
            (folder / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Missing archived"):
                verify_match(folder, meta)
            (folder / "report.html").write_text("<html>Review</html>", encoding="utf-8")
            self.assertEqual(verify_match(folder, meta)["match_id"], "123")
            with self.assertRaisesRegex(ValueError, "publication scope"):
                verify_match(folder, {**meta, "publication_scope": "private"})
            (folder / "metrics.json").write_text(json.dumps({**metrics, "match_id": "456"}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "identity"):
                verify_match(folder, meta)
            (folder / "metrics.json").write_text(json.dumps({**metrics, "source_revision": "c" * 40}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "source mismatch"):
                verify_match(folder, meta)

            wfolder = Path(temp) / "reports/2026-27/2026-W50"
            wfolder.mkdir(parents=True)
            (wfolder / "report.html").write_text("<html>Week</html>", encoding="utf-8")
            wmeta = {"week": "2026-W50", "source_revision": "a" * 40}
            save = lambda cutoff: (wfolder / "metrics.json").write_text(json.dumps({"source_revision": "a" * 40, "cutoff_exclusive": cutoff}), encoding="utf-8")
            save("2026-12-07")
            verify_week(wfolder, wmeta)
            with self.assertRaisesRegex(ValueError, "Week mismatch"):
                verify_week(wfolder, {**wmeta, "week": "2026-W51"})
            save("2026-12-14")
            with self.assertRaisesRegex(ValueError, "Cutoff mismatch"):
                verify_week(wfolder, wmeta)

    def test_weekly_plan_and_schema_limits_agreement(self):
        item = lambda action="Call the ball", why="We lost 5 in a row": {"action": {"en": action, "ru": action}, "why": {"en": why, "ru": why}}
        report_verify.validate_plan([item()] * 3)
        report_verify.validate_plan([item("a" * 90, "w" * 140)])
        for plan, message in (([], "1 to 3"), ([item()] * 4, "1 to 3"), ([item("a" * 91)], "at most 90"),
                              ([item(why="w" * 141)], "at most 140"), ([{"action": item()["action"]}], "exactly"),
                              ([{**item(), "why": "plain"}], "bilingual")):
            with self.subTest(message=message), self.assertRaisesRegex(EditorialError, message):
                report_verify.validate_plan(plan)

        path = max((REPO / "reports/2026-27/weeks").glob("*.json"))
        editorial = json.loads(path.read_text(encoding="utf-8"))["editorial"]
        report_verify.validate_weekly_editorial({**editorial, "plan": [item()]})
        with self.assertRaisesRegex(EditorialError, "plan"):
            report_verify.validate_weekly_editorial({**editorial, "plan": []})

        schema = json.loads((REPO / "schemas/weekly-editorial.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["plan"]["maxItems"], report_verify.PLAN_ITEMS)
        fields = schema["$defs"]["PlanItem"]["properties"]
        self.assertEqual({k: v["properties"][lang]["maxLength"] for k, v in fields.items() for lang in ("en", "ru")},
                         report_verify.PLAN_LENGTH)


if __name__ == "__main__":
    unittest.main()
