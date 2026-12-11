import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import finalize_archive as fa
from build_site import collect, collect_matches

REPO = Path(__file__).resolve().parent.parent
SRC = "a" * 40
SKILL_REV = "b" * 40
PREV = "c" * 40
TEAM = "Spaarnestad HS 11"
REC = {"manifest.json": "d" * 64}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.week = self.root / "reports" / "2026-27" / "2026-W50"
        self.match = self.root / "match-reviews" / "2026-27" / "123"
        for f in (self.week, self.match):
            f.mkdir(parents=True)
        self.wmetrics = {"source_revision": SRC, "cutoff_exclusive": "2026-12-07", "knowledge_cutoff": "2026-12-10T19:00:00+01:00",
                         "teams": {TEAM: {"reconstructed_position": 3, "season": {"points": 10, "points_per_match": 2.0}}}}
        self.mmetrics = {"match_id": "123", "season": "2026-27", "match_date": "2026-12-04", "source_revision": SRC,
                         "recording_sha256": REC, "opponent": "Opp", "official_result": [1, 3], "home": True,
                         "logged_rallies": 4, "expected_rallies": 5, "analytical_eligibility": {"season_rate_aggregation": False}}
        self.put(self.week, self.wmetrics, "v1")
        self.put(self.match, self.mmetrics, "v1")

    def put(self, folder, metrics, body):
        (folder / "metrics.json").write_text(json.dumps(metrics))
        (folder / "report.html").write_text(f"<html>{body}</html>")
        (folder / "report.md").write_text(body)

    def fields(self, **kw):
        return {"authoring_skill_revision": SKILL_REV, "generated_at": "2026-12-11T10:00:00Z", **kw}

    def meta(self, folder):
        return json.loads((folder / "metadata.json").read_text())


class FinalizeTests(Base):
    def test_fresh_original_week_and_match(self):
        self.assertEqual(fa.finalize(self.week, self.fields(checked_at="2026-12-11T09:00:00Z")), "written")
        self.assertEqual(fa.finalize(self.match, self.fields(evidence_cutoff="2026-12-10T19:00:00+01:00")), "written")
        m = self.meta(self.week)
        self.assertEqual(list(m), ["week", "edition", "source_revision", "knowledge_cutoff", "checked_at", "generated_at",
                                   "authoring_skill", "authoring_skill_revision", "sha256"])
        self.assertEqual(m["edition"], "original")
        self.assertEqual(m["source_revision"], SRC)
        self.assertEqual(list(m["sha256"]), ["report.html", "report.md", "metrics.json"])
        mm = self.meta(self.match)
        self.assertEqual(mm["publication_scope"], "team_only")
        self.assertEqual(mm["recording_sha256"], REC)
        self.assertEqual(list(mm)[:4], ["match_id", "source_revision", "recording_sha256", "publication_scope"])

    def test_output_accepted_by_build_site(self):
        fa.finalize(self.week, self.fields())
        fa.finalize(self.match, self.fields())
        self.assertEqual(collect(self.root / "reports")[0]["week"], "2026-W50")
        self.assertEqual(collect_matches(self.root / "match-reviews")[0]["match_id"], "123")

    def test_idempotent_rerun_does_not_rewrite(self):
        fa.finalize(self.week, self.fields())
        before = (self.week / "metadata.json").read_bytes()
        with mock.patch.object(fa, "write_atomic", side_effect=AssertionError("rewrote")):
            self.assertEqual(fa.finalize(self.week, self.fields(generated_at="2027-01-01T00:00:00Z")), "unchanged")
        self.assertEqual((self.week / "metadata.json").read_bytes(), before)

    def test_readback_detects_tampering(self):
        real = fa.write_atomic

        def tamper(path, text):
            real(path, text)
            (path.parent / "report.md").write_text("tampered")
        with mock.patch.object(fa, "write_atomic", tamper):
            with self.assertRaises(fa.FinalizeError):
                fa.finalize(self.week, self.fields())

    def test_check_detects_changed_file_and_exit_code(self):
        fa.finalize(self.week, self.fields())
        (self.week / "report.html").write_text("changed")
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            self.assertEqual(fa.main([str(self.week), "--check"]), 1)
        self.assertIn("changed archived source", err.getvalue())

    def test_refuses_changed_content_without_revised(self):
        fa.finalize(self.week, self.fields())
        old = (self.week / "metadata.json").read_bytes()
        (self.week / "report.md").write_text("edited")
        with self.assertRaisesRegex(fa.FinalizeError, "refusing to overwrite"):
            fa.finalize(self.week, self.fields())
        self.assertEqual((self.week / "metadata.json").read_bytes(), old)
        self.assertEqual((self.week / "report.md").read_text(), "edited")

    def test_revised_edition_records_previous_revision(self):
        fa.finalize(self.match, self.fields())
        self.put(self.match, self.mmetrics, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "requires"):
            fa.finalize(self.match, self.fields(), "revised")
        fa.finalize(self.match, self.fields(editorial_reason="requested", previous_report_revision=PREV,
                                            evidence_cutoff="2026-12-10T19:00:00+01:00", corrections=["fix"]), "revised")
        m = self.meta(self.match)
        self.assertEqual((m["edition"], m["previous_report_revision"], m["editorial_reason"]), ("revised", PREV, "requested"))
        self.assertEqual(m["corrections"], ["fix"])
        collect_matches(self.root / "match-reviews")

    def test_revised_week_carries_original_revision_and_cli(self):
        fa.finalize(self.week, self.fields())
        self.put(self.week, self.wmetrics, "v2")
        args = [str(self.week), "--edition", "revised", "--editorial-reason", "why", "--previous-revision", PREV,
                "--original-revision", PREV, "--authoring-skill-revision", SKILL_REV, "--correction", "one"]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(fa.main(args), 0)
        m = self.meta(self.week)
        self.assertEqual((m["edition"], m["previous_revision"], m["original_revision"]), ("revised", PREV, PREV))
        self.assertEqual(m["knowledge_cutoff"], "2026-12-10T19:00:00+01:00")
        self.assertEqual(list(m)[-2:], ["authoring_skill_revision", "sha256"])
        self.put(self.week, self.wmetrics, "v3")
        fa.finalize(self.week, self.fields(editorial_reason="again", previous_revision="e" * 40), "revised")
        self.assertEqual(self.meta(self.week)["original_revision"], PREV)

    def test_revised_requires_existing_archive_and_real_commit_format(self):
        with self.assertRaisesRegex(fa.FinalizeError, "no metadata.json"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=PREV), "revised")
        fa.finalize(self.week, self.fields())
        self.put(self.week, self.wmetrics, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "40-character"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision="abc"), "revised")

    def test_week_and_cutoff_mismatch_refused(self):
        self.wmetrics["cutoff_exclusive"] = "2026-12-08"
        self.put(self.week, self.wmetrics, "v1")
        with self.assertRaisesRegex(fa.FinalizeError, "Cutoff mismatch"):
            fa.finalize(self.week, self.fields())
        self.assertFalse((self.week / "metadata.json").exists())
        with self.assertRaisesRegex(fa.FinalizeError, "Not a weekly"):
            fa.finalize(self.root / "reports" / "2026-27", self.fields())

    def test_match_identity_and_recording_mismatch_refused(self):
        with self.assertRaisesRegex(fa.FinalizeError, "recording_sha256 disagrees"):
            fa.finalize(self.match, self.fields(recording_sha256={"manifest.json": "e" * 64}))
        self.mmetrics["match_id"] = "999"
        self.put(self.match, self.mmetrics, "v1")
        with self.assertRaisesRegex(fa.FinalizeError, "identity mismatch"):
            fa.finalize(self.match, self.fields())
        self.assertFalse((self.match / "metadata.json").exists())

    def test_scope_and_score_validated(self):
        with self.assertRaisesRegex(fa.FinalizeError, "publication_scope disagrees"):
            fa.finalize(self.match, self.fields(publication_scope="public"))
        self.mmetrics["official_result"] = [1, -3]
        self.put(self.match, self.mmetrics, "v1")
        with self.assertRaisesRegex(fa.FinalizeError, "Invalid match score"):
            fa.finalize(self.match, self.fields())

    def test_never_alters_archive_files(self):
        before = {n: (self.week / n).read_bytes() for n in fa.ARCHIVE_FILES}
        fa.finalize(self.week, self.fields())
        self.assertEqual(before, {n: (self.week / n).read_bytes() for n in fa.ARCHIVE_FILES})
        self.assertEqual(sorted(p.name for p in self.week.iterdir()), ["metadata.json", "metrics.json", "report.html", "report.md"])

    def test_skill_revision_derived_from_git(self):
        fields = {"generated_at": "2026-12-11T10:00:00Z"}
        fa.finalize(self.week, fields, repo=REPO)
        self.assertRegex(self.meta(self.week)["authoring_skill_revision"], r"^[0-9a-f]{40}$")


class TrackedArchiveTests(unittest.TestCase):
    def test_check_all_passes_on_tracked_archives(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(fa.main(["--check", "--all"]), 0)
        self.assertGreaterEqual(out.getvalue().count("OK "), 15)


if __name__ == "__main__":
    unittest.main()
