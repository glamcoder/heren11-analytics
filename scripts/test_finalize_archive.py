import csv
import hashlib
import io
import json
import subprocess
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

    def git(self, *args):
        r = subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                           cwd=self.root, capture_output=True, text=True, check=True)
        return r.stdout.strip()

    def commit(self):
        if not (self.root / ".git").exists():
            self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "c")
        return self.git("rev-parse", "HEAD")

    def empty_commit(self):
        self.git("init", "-q")
        self.git("commit", "--allow-empty", "-q", "-m", "e")
        return self.git("rev-parse", "HEAD")

    def meta(self, folder):
        return json.loads((folder / "metadata.json").read_text())


class PlayerArchiveTests(Base):
    """Use the existing synthetic player fixture in a tiny versioned publication."""
    def setUp(self):
        super().setUp()
        fixture = REPO / "scripts/fixtures/player_pilot"
        self.mid = "999999999"
        self.folder = self.root / "match-reviews/2099-00" / self.mid
        self.video = self.root / "data/analytics/video"
        src = self.video / "matches" / (self.mid + ".json")
        self.directory = "recordings/player-evidence/2099-00/" + self.mid
        evidence = self.root / self.directory
        export = self.root / "recordings/matches/2099-00" / self.mid
        for directory in (self.folder, src.parent, evidence, export):
            directory.mkdir(parents=True)
        from analyze_recordings import FIELDS_V11
        with (export / "rallies.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, FIELDS_V11)
            writer.writeheader()
            us = them = 0
            for row in csv.DictReader((fixture / "rallies.csv").read_text().splitlines()):
                row.update(score_us_before=us, score_them_before=them)
                us += row["winner"] == "us"
                them += row["winner"] == "them"
                writer.writerow(dict(row, score_us_after=us, score_them_after=them))
        manifest = json.loads((fixture / "manifest.json").read_bytes())
        manifest["sha256"]["rallies.csv"] = fa.digest(export / "rallies.csv")
        (export / "manifest.json").write_text(json.dumps(manifest))
        match = json.loads((fixture / "match.json").read_bytes())
        match.update(official_result=[3, 0], available_at="2099-09-01T10:00:00Z", match_date="2099-09-01")
        match["source_sha256"] = {name: fa.digest(export / name) for name in ("manifest.json", "rallies.csv")}
        src.write_text(json.dumps(match))
        actions = json.loads((fixture / "actions.json").read_bytes())
        actions["source_sha256"] = {**match["source_sha256"], "match.json": fa.digest(src)}
        self.actions = evidence / "player-actions.json"
        self.actions.write_text(json.dumps(actions))
        anchors = {"schema_version": "pilot-0.2", "match_id": self.mid, "sets": {},
                   "source_sha256": {"match.json": fa.digest(src), "rallies.csv": fa.digest(export / "rallies.csv")}}
        (evidence / "anchors.json").write_text(json.dumps(anchors))
        (self.video / "reconciliation.json").write_text(json.dumps({"matches": [{"match_id": self.mid, "state": "verified"}]}))
        (self.video / "current.json").write_text('{"quarantined_match_ids":[]}')
        self.rev = self.commit()
        self.metrics = {**match, "recording_sha256": match["source_sha256"], "source_revision": self.rev}
        self.put(self.folder, self.metrics, "synthetic")

    def get_extension(self):
        return fa.player_analysis(self.folder, self.metrics, self.directory, self.rev)

    def test_scoped_revision_preserves_team_evidence_and_rejects_forged_counts(self):
        fa.finalize(self.folder, self.fields())
        previous = self.commit()
        self.metrics["player_analysis"] = self.get_extension()
        self.put(self.folder, self.metrics, "revised")
        fields = self.fields(evidence_cutoff="2099-09-02T10:00:00Z", previous_report_revision=previous,
                             editorial_reason="Reviewed individual evidence")
        fa.finalize(self.folder, fields, "revised")
        self.assertEqual(self.meta(self.folder)["publication_scope"], "team_and_hs11_players")
        with mock.patch.object(fa, "validate_player_analysis", side_effect=AssertionError("ran live calculator")):
            self.actions.rename(self.actions.with_suffix(".later-edition"))
            self.assertEqual(fa.check(self.folder), "match")
            self.actions.with_suffix(".later-edition").rename(self.actions)
        self.metrics["player_analysis"]["players"]["players"][0]["skills"]["serve"]["eligible_attempts"] = 999
        self.put(self.folder, self.metrics, "altered")
        with self.assertRaisesRegex(fa.FinalizeError, "differs from the deterministic"):
            fa.finalize(self.folder, fields, "revised")
        # A recomputed archive hash cannot bless altered figures on Pages or --check.
        meta = self.meta(self.folder)
        meta["sha256"] = fa.hashes(self.folder)
        (self.folder / "metadata.json").write_text(json.dumps(meta))
        with self.assertRaisesRegex(fa.FinalizeError, "differs from the finalized digest"):
            fa.check(self.folder)
        self.metrics["player_analysis"] = {**self.get_extension(), "unsupported": "extra"}
        self.put(self.folder, self.metrics, "altered")
        with self.assertRaisesRegex(ValueError, "differs from the finalized digest"):
            fa.verify_match(self.folder, meta)

    def test_restricted_player_extension_can_be_finalized(self):
        src = self.video / "matches" / (self.mid + ".json")
        match = json.loads(src.read_bytes())
        match["analytical_eligibility"]["season_rate_aggregation"] = False
        src.write_text(json.dumps(match))
        actions = json.loads(self.actions.read_bytes())
        actions["source_sha256"]["match.json"] = fa.digest(src)
        self.actions.write_text(json.dumps(actions))
        anchors_path = self.actions.with_name("anchors.json")
        anchors = json.loads(anchors_path.read_bytes())
        anchors["source_sha256"]["match.json"] = fa.digest(src)
        anchors_path.write_text(json.dumps(anchors))
        # Only commit source inputs, not the unfinished report archive.
        self.git("add", "data", "recordings")
        self.git("commit", "-q", "-m", "restricted evidence")
        self.rev = self.git("rev-parse", "HEAD")
        self.metrics = {**match, "recording_sha256": match["source_sha256"], "source_revision": self.rev}
        extension = self.get_extension()
        self.assertTrue(extension["players"]["performance_allowed"])
        self.assertFalse(extension["rotations"]["eligibility"]["rates_allowed"])
        self.metrics["player_analysis"] = extension
        self.put(self.folder, self.metrics, "restricted sample")
        fa.finalize(self.folder, self.fields(evidence_cutoff="2099-09-02T10:00:00Z"))
        self.assertEqual(fa.check(self.folder), "match")

    def test_prepare_and_finalize_without_evidence_commit(self):
        doc = json.loads(self.actions.read_bytes())
        doc["source_sha256"] = {}
        self.actions.write_text(json.dumps(doc))
        anchors = self.actions.with_name("anchors.json")
        data = json.loads(anchors.read_bytes())
        data["source_sha256"] = {}
        anchors.write_text(json.dumps(data))
        self.assertEqual(fa.main([str(self.folder), "--prepare-player-analysis", self.directory]), 0)
        metrics = json.loads((self.folder / "metrics.json").read_bytes())
        self.assertIsNone(metrics["player_analysis"]["evidence_revision"])
        self.assertEqual(metrics["player_analysis"]["players"]["players"][0]["skills"]["serve"]["eligible_attempts"], 4)
        fa.finalize(self.folder, self.fields(evidence_cutoff="2099-09-02T10:00:00Z"))
        self.assertEqual(fa.check(self.folder), "match")
        self.actions.write_text(self.actions.read_text() + " ")
        with self.assertRaisesRegex(fa.FinalizeError, "differs from the deterministic"):
            fa.finalize(self.folder, self.fields(evidence_cutoff="2099-09-02T10:00:00Z"))

    def test_independent_player_data_before_report(self):
        from analyze_recordings import write_player_products

        export_root = self.root / "recordings/matches"
        team = json.loads((self.video / "matches" / (self.mid + ".json")).read_bytes())
        self.assertTrue(write_player_products(export_root, self.video, [team]))
        path = self.video / "player-analysis" / (self.mid + ".json")
        extension = json.loads(path.read_bytes())
        self.assertIsNone(extension["evidence_revision"])
        self.assertFalse((self.folder / "metadata.json").exists())
        self.assertEqual(extension["players"]["players"][0]["skills"]["serve"]["eligible_attempts"], 4)
        self.git("add", "data", "recordings")
        self.git("commit", "-q", "-m", "accepted independent data product")
        rev = self.git("rev-parse", "HEAD")
        metrics = {**team, "source_revision": rev, "recording_sha256": team["source_sha256"],
                   "player_analysis": extension}
        self.put(self.folder, metrics, "independent author")
        fa.validate_report_source(self.root, self.folder, {"evidence_cutoff": "2099-09-02T10:00:00Z",
                                                           "authoring_skill_revision": rev})
        fa.finalize(self.folder, self.fields(evidence_cutoff="2099-09-02T10:00:00Z"))
        self.assertEqual(fa.check(self.folder), "match")
        # A stale sidecar cannot become current data, but the report stays frozen.
        self.actions.write_text(self.actions.read_text().replace('"match_id":', '"invalid":'))
        self.assertTrue(write_player_products(export_root, self.video, [team]))
        self.assertFalse(path.exists())
        self.assertEqual(fa.check(self.folder), "match")

    def test_new_team_report_rejects_recording_held_at_pr_base(self):
        fields = self.fields(authoring_skill_revision=self.rev,
                             evidence_cutoff="2099-09-02T10:00:00Z")
        current = self.video / "current.json"
        recon = self.video / "reconciliation.json"
        # Another match's quarantine must not block this one.
        current.write_text(json.dumps({"quarantined_match_ids": ["123"]}))
        self.git("add", "data")
        self.git("commit", "-q", "-m", "unrelated held match")
        fa.validate_report_source(self.root, self.folder, fields)
        # Keep the verified source pin but hold this match at the PR base.
        for quarantined, state in (([self.mid], "verified"), ([], "pending_review")):
            with self.subTest(quarantined=quarantined, state=state):
                current.write_text(json.dumps({"quarantined_match_ids": quarantined}))
                recon.write_text(json.dumps({"matches": [{"match_id": self.mid, "state": state}]}))
                self.git("add", "data")
                self.git("commit", "-q", "-m", "recording held")
                with self.assertRaisesRegex(fa.FinalizeError, "at PR base"):
                    fa.validate_report_source(self.root, self.folder, fields)
        base = self.git("rev-parse", "HEAD")
        # Team-only candidate with valid old evidence must also fail the actual PR path.
        (self.folder / "metadata.json").write_text(json.dumps(fields))
        self.commit()
        with self.assertRaisesRegex(fa.FinalizeError, "at PR base"):
            fa.check_pr(self.root, base)

    def test_stale_evidence_or_quarantine_blocks_preparation(self):
        with self.actions.open("a") as out:
            out.write(" ")
        with self.assertRaisesRegex(fa.FinalizeError, "differ from the pinned"):
            self.get_extension()
        (self.video / "current.json").write_text(json.dumps({"quarantined_match_ids": [self.mid]}))
        with self.assertRaisesRegex(fa.FinalizeError, "quarantine"):
            self.get_extension()


class FinalizeTests(Base):
    def test_ordinary_pr_finalizes_original_then_revised_week(self):
        # Keep the independent source on main before the author creates an archive.
        for f in (self.week, self.match):
            for file in f.iterdir():
                file.unlink()
        source = self.root / "data/analytics/history/2026-27/2026-W50.json"
        source.parent.mkdir(parents=True)
        snapshot = {k: v for k, v in self.wmetrics.items() if k not in ("source_revision", "knowledge_cutoff")}
        source.write_text(json.dumps(snapshot))
        # A faithful authored copy may normalize an integral decimal to int.
        self.wmetrics["teams"][TEAM]["season"]["points_per_match"] = 2
        base = self.commit()
        self.wmetrics["source_revision"] = base
        self.put(self.week, self.wmetrics, "original")
        request = self.fields(authoring_skill_revision=base, knowledge_cutoff=self.wmetrics["knowledge_cutoff"])
        (self.week / "metadata.json").write_text(json.dumps(request))
        self.commit()
        def compute(base):
            stdout = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(io.StringIO()):
                self.assertEqual(fa.check_pr(self.root, base), 1)
            metadata = stdout.getvalue().split("FINALIZED_METADATA ", 1)[1].split("\n", 1)[1].split("END_FINALIZED_METADATA")[0]
            (self.week / "metadata.json").write_text(metadata)
            self.commit()
            self.assertEqual(fa.check_pr(self.root, base), 0)
        compute(base)
        prior = self.git("rev-parse", "HEAD")
        (self.week / "report.html").write_text("<html>revised</html>")
        (self.week / "report.md").write_text("revised")
        self.wmetrics["additional_context"] = {"note": "new top-level context"}
        (self.week / "metrics.json").write_text(json.dumps(self.wmetrics))
        request.update(edition="revised", previous_revision=prior, editorial_reason="Independent review")
        (self.week / "metadata.json").write_text(json.dumps(request))
        self.commit()
        compute(prior)
        self.assertEqual(self.meta(self.week)["edition"], "revised")
        self.assertEqual(self.meta(self.week)["previous_revision"], prior)

    def test_numeric_value_equivalence_is_exact_and_preserves_types(self):
        eq = lambda a, b: fa.same_numeric_value(fa._exact_json(a), fa._exact_json(b))
        self.assertTrue(eq('{"x":[1,2.50]}', '{"x":[1.0,2.5]}'))
        for a, b in (("1", "true"), ("1", '"1"'), ("1", "1.01"),
                     ("0.1234567890123456789", "0.1234567890123456790")):
            with self.subTest(a=a, b=b):
                self.assertFalse(eq(a, b))
        # Historical frozen evidence comparisons must remain strict.
        self.assertFalse(fa._same(fa._exact_json("1"), fa._exact_json("1.0")))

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

    def revise_fields(self, prev, **kw):
        return self.fields(editorial_reason="requested", previous_revision=prev,
                           evidence_cutoff="2026-12-10T19:00:00+01:00", **kw)

    def test_revised_edition_records_previous_revision(self):
        fa.finalize(self.match, self.fields())
        prev = self.commit()
        self.put(self.match, self.mmetrics, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "requires"):
            fa.finalize(self.match, self.fields(), "revised")
        fa.finalize(self.match, self.revise_fields(prev, corrections=["fix"]), "revised")
        m = self.meta(self.match)
        self.assertEqual((m["edition"], m["previous_report_revision"], m["editorial_reason"]), ("revised", prev, "requested"))
        self.assertEqual(m["corrections"], ["fix"])
        collect_matches(self.root / "match-reviews")

    def test_revised_week_carries_original_revision_and_cli(self):
        fa.finalize(self.week, self.fields())
        orig = self.commit()
        self.put(self.week, self.wmetrics, "v2")
        args = [str(self.week), "--edition", "revised", "--editorial-reason", "why", "--previous-revision", orig,
                "--original-revision", orig, "--authoring-skill-revision", SKILL_REV, "--correction", "one"]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(fa.main(args), 0)
        m = self.meta(self.week)
        self.assertEqual((m["edition"], m["previous_revision"], m["original_revision"]), ("revised", orig, orig))
        self.assertEqual(m["knowledge_cutoff"], "2026-12-10T19:00:00+01:00")
        self.assertEqual(list(m)[-2:], ["authoring_skill_revision", "sha256"])
        second = self.commit()
        self.put(self.week, self.wmetrics, "v3")
        fa.finalize(self.week, self.fields(editorial_reason="again", previous_revision=second), "revised")
        self.assertEqual(self.meta(self.week)["original_revision"], orig)
        # an existing original_revision can never be replaced or cleared
        third = self.commit()
        self.put(self.week, self.wmetrics, "v4")
        for bad in (second, None):
            with self.assertRaisesRegex(fa.FinalizeError, "original_revision cannot|cannot be replaced"):
                fa.finalize(self.week, self.fields(editorial_reason="x", previous_revision=third, original_revision=bad), "revised")

    def test_revised_requires_existing_archive_and_git(self):
        with self.assertRaisesRegex(fa.FinalizeError, "no metadata.json"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=PREV), "revised")
        fa.finalize(self.week, self.fields())
        self.put(self.week, self.wmetrics, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "inside the git repository"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=PREV), "revised")
        self.commit()
        with self.assertRaisesRegex(fa.FinalizeError, "40-character"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision="abc"), "revised")

    def test_previous_revision_must_contain_the_archive(self):
        early = self.empty_commit()
        fa.finalize(self.week, self.fields())
        self.commit()
        self.put(self.week, self.wmetrics, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "tree contains"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=early), "revised")
        with self.assertRaisesRegex(fa.FinalizeError, "not a commit"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=PREV), "revised")

    def test_previous_revision_must_match_on_disk_prior_edition(self):
        fa.finalize(self.week, self.fields())
        first = self.commit()
        self.put(self.week, self.wmetrics, "v2")
        fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=first), "revised")
        self.commit()
        self.put(self.week, self.wmetrics, "v3")
        with self.assertRaisesRegex(fa.FinalizeError, "does not hold the current on-disk prior edition"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=first), "revised")

    def test_original_revision_supplied_must_contain_archive(self):
        early = self.empty_commit()
        fa.finalize(self.week, self.fields())
        prev = self.commit()
        self.put(self.week, self.wmetrics, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "original_revision"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=prev, original_revision=early), "revised")

    def test_revised_requires_frozen_metrics_and_cutoff(self):
        fa.finalize(self.week, self.fields())
        prev = self.commit()
        self.wmetrics["teams"][TEAM]["season"]["points"] = 99
        self.put(self.week, self.wmetrics, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "byte-identical"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=prev), "revised")
        self.assertEqual(self.meta(self.week)["edition"], "original")
        self.wmetrics["teams"][TEAM]["season"]["points"] = 10
        self.put(self.week, self.wmetrics, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "knowledge_cutoff disagrees"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=prev,
                                               knowledge_cutoff="2030-01-01T00:00:00Z"), "revised")

    def additive_setup(self):
        fa.finalize(self.week, self.fields())
        prev = self.commit()
        return prev

    def test_weekly_additive_metrics_allowed_with_revised_edition(self):
        prev = self.additive_setup()
        self.wmetrics["recording_analytics"] = {"eligible_matches": 3}
        self.put(self.week, self.wmetrics, "v2")
        fa.finalize(self.week, self.fields(editorial_reason="requested", previous_revision=prev), "revised")
        self.assertEqual(self.meta(self.week)["edition"], "revised")
        fa.check(self.week)

    def test_additive_check_is_exact_and_type_strict(self):
        import finalize_archive as fa
        old = b'{"a":{"ppm":2.0},"n":1,"b":true}'
        self.assertFalse(fa.strictly_additive(old, b'{"a":{"ppm":2.0000000000000001},"n":1,"b":true,"x":1}'))
        self.assertFalse(fa.strictly_additive(old, b'{"a":{"ppm":2.0},"n":1.0,"b":true,"x":1}'))
        self.assertFalse(fa.strictly_additive(old, b'{"a":{"ppm":2.0},"n":1,"b":1,"x":1}'))
        self.assertFalse(fa.strictly_additive(old, b'{"a":{"ppm":2.0},"n":1}'))
        self.assertTrue(fa.strictly_additive(old, b'{"a":{"ppm":2.0},"n":1,"b":true,"x":{"y":[1]}}'))

    def test_weekly_additive_metrics_refused_without_revised_edition(self):
        self.additive_setup()
        self.wmetrics["recording_analytics"] = {"eligible_matches": 3}
        self.put(self.week, self.wmetrics, "v2")
        with self.assertRaises(fa.FinalizeError):
            fa.finalize(self.week, self.fields())
        self.assertEqual(self.meta(self.week)["edition"], "original")

    def test_weekly_modified_existing_key_refused_even_with_additions(self):
        prev = self.additive_setup()
        self.wmetrics["recording_analytics"] = {}
        self.wmetrics["cutoff_exclusive"] = "2026-12-14"
        self.put(self.week, self.wmetrics, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "byte-identical"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=prev), "revised")

    def test_weekly_removed_key_refused(self):
        prev = self.additive_setup()
        del self.wmetrics["teams"]
        self.wmetrics["recording_analytics"] = {}
        self.put(self.week, self.wmetrics, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "byte-identical"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=prev), "revised")

    def pin_recording(self, opponent, manifest):
        """Commit a recording export and analytics for match 123; return (commit, metrics.json content)."""
        rec = self.root / "recordings" / "matches" / "2026-27" / "123"
        rec.mkdir(parents=True, exist_ok=True)
        (rec / "manifest.json").write_text(manifest)
        analytics = {k: v for k, v in self.mmetrics.items() if k not in ("source_revision", "recording_sha256")}
        analytics["opponent"] = opponent
        out = self.root / "data" / "analytics" / "video" / "matches"
        out.mkdir(parents=True, exist_ok=True)
        (out / "123.json").write_text(json.dumps(analytics))
        rev = self.commit()
        digest = hashlib.sha256(manifest.encode()).hexdigest()
        return rev, {**analytics, "source_revision": rev, "recording_sha256": {"manifest.json": digest}}

    def test_match_metrics_may_change_only_with_pinned_new_recording(self):
        fa.finalize(self.match, self.fields())
        prev = self.commit()
        self.mmetrics["opponent"] = "Other"
        self.put(self.match, self.mmetrics, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "byte-identical"):
            fa.finalize(self.match, self.revise_fields(prev), "revised")
        # forged: changed result and an unverifiable recording hash
        forged = {**self.mmetrics, "official_result": [99, 0], "recording_sha256": {}}
        self.put(self.match, forged, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "byte-identical"):
            fa.finalize(self.match, self.revise_fields(prev), "revised")
        rev, genuine = self.pin_recording("Other", "manifest-v2")
        forged = {**genuine, "recording_sha256": {"manifest.json": "f" * 64}}
        self.put(self.match, forged, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "does not match the recording export"):
            fa.finalize(self.match, self.revise_fields(prev), "revised")
        forged = {**genuine, "official_result": [99, 0]}
        self.put(self.match, forged, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "does not match data/analytics"):
            fa.finalize(self.match, self.revise_fields(prev), "revised")
        self.put(self.match, genuine, "v2")
        self.assertEqual(fa.finalize(self.match, self.revise_fields(prev), "revised"), "written")

    def test_tree_is_not_a_previous_revision(self):
        fa.finalize(self.week, self.fields())
        self.commit()
        tree = self.git("rev-parse", "HEAD^{tree}")
        self.put(self.week, self.wmetrics, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "not a commit"):
            fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=tree), "revised")

    def test_partial_or_malformed_recording_hashes_do_not_unlock_metrics_change(self):
        self.mmetrics["recording_sha256"] = {"manifest.json": "d" * 64, "other.json": "e" * 64}
        self.put(self.match, self.mmetrics, "v1")
        fa.finalize(self.match, self.fields())
        prev = self.commit()
        rev, genuine = self.pin_recording("Other", "manifest-v2")
        digest = genuine["recording_sha256"]["manifest.json"]
        cases = {
            "partial": {"manifest.json": digest},
            "missing key": {"other.json": "f" * 64},
            "extra key": {"manifest.json": digest, "other.json": "e" * 64, "extra.json": "f" * 64},
            "malformed hex": {"manifest.json": "ZZ" + digest[2:], "other.json": "e" * 64},
            "missing map": None,
            "not a map": "abc",
        }
        for name, rec in cases.items():
            with self.subTest(name):
                forged = {k: v for k, v in genuine.items() if k != "recording_sha256"}
                if name != "missing map":
                    forged["recording_sha256"] = rec
                self.put(self.match, forged, "v2")
                with self.assertRaises(fa.FinalizeError):
                    fa.finalize(self.match, self.revise_fields(prev), "revised")
        self.assertEqual(self.meta(self.match)["edition"] if "edition" in self.meta(self.match) else "original", "original")

    def test_tree_and_blob_are_not_previous_revisions(self):
        fa.finalize(self.week, self.fields())
        self.commit()
        blob = self.git("rev-parse", "HEAD:reports/2026-27/2026-W50/report.md")
        tree = self.git("rev-parse", "HEAD^{tree}")
        self.put(self.week, self.wmetrics, "v2")
        for obj in (tree, blob):
            with self.assertRaisesRegex(fa.FinalizeError, "not a commit"):
                fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=obj), "revised")

    def snapshot(self, folder):
        return {p.name: p.read_bytes() for p in sorted(folder.iterdir())}

    def test_wrong_shaped_match_metrics_leave_archive_byte_identical(self):
        fa.finalize(self.match, self.fields())
        prev = self.commit()
        for bad in ([1, 2], {**self.mmetrics, "recording_sha256": "x"}, {**self.mmetrics, "official_result": 5}):
            self.put(self.match, bad, "v2")
            before = self.snapshot(self.match)
            with self.assertRaises(fa.FinalizeError):
                fa.finalize(self.match, self.revise_fields(prev), "revised")
            self.assertEqual(self.snapshot(self.match), before)

    def test_unexpected_readback_error_restores_prior_metadata(self):
        fa.finalize(self.match, self.fields())
        prev = self.commit()
        prior = (self.match / "metadata.json").read_bytes()
        self.put(self.match, self.mmetrics, "v2")
        calls = []

        def boom(folder, meta):
            calls.append(1)
            if len(calls) >= 2:
                raise TypeError("wrong shape")
        with mock.patch.object(fa, "verify_match", boom):
            with self.assertRaisesRegex(fa.FinalizeError, "prior metadata restored"):
                fa.finalize(self.match, self.revise_fields(prev), "revised")
        self.assertEqual((self.match / "metadata.json").read_bytes(), prior)

    def test_rollback_restores_crlf_metadata_bytes(self):
        fa.finalize(self.week, self.fields())
        path = self.week / "metadata.json"
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        prev = self.commit()
        prior = path.read_bytes()
        self.assertIn(b"\r\n", prior)
        self.put(self.week, self.wmetrics, "v2")
        real, calls = fa.write_atomic, []

        def tamper_once(p, text):
            real(p, text)
            if not calls:
                calls.append(1)
                (p.parent / "report.md").write_text("tampered")
        with mock.patch.object(fa, "write_atomic", tamper_once):
            with self.assertRaisesRegex(fa.FinalizeError, "prior metadata restored"):
                fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=prev), "revised")
        self.assertEqual(path.read_bytes(), prior)

    def test_absent_match_edition_is_original(self):
        fa.finalize(self.match, self.fields())
        meta = self.meta(self.match)
        del meta["edition"]
        (self.match / "metadata.json").write_text(json.dumps(meta))
        self.assertEqual(fa.check(self.match), "match")
        self.assertEqual(fa.finalize(self.match, self.fields()), "unchanged")
        collect_matches(self.root / "match-reviews")

    def test_check_validates_cutoff_and_revision_format(self):
        fa.finalize(self.week, self.fields(knowledge_cutoff="2026-12-10T19:00:00+01:00"))
        good = self.meta(self.week)
        for patch, msg in (({"edition": "revised", "editorial_reason": "r", "previous_revision": "invalid",
                             "knowledge_cutoff": "2026-12-10T19:00:00+01:00"}, "40-character"),
                           ({"knowledge_cutoff": "2030-01-01T00:00:00Z"}, "knowledge_cutoff disagrees"),
                           ({"original_revision": "zz"}, "40-character")):
            (self.week / "metadata.json").write_text(json.dumps({**good, **patch}))
            with self.assertRaisesRegex(fa.FinalizeError, msg):
                fa.check(self.week)
            with self.assertRaisesRegex(fa.FinalizeError, msg):
                fa.finalize(self.week, self.fields())

    def test_original_revision_comes_from_previous_commit_not_working_copy(self):
        fa.finalize(self.week, self.fields())
        orig = self.commit()
        self.put(self.week, self.wmetrics, "v2")
        fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=orig, original_revision=orig), "revised")
        prev = self.commit()
        meta = self.meta(self.week)
        meta["original_revision"] = "9" * 40
        (self.week / "metadata.json").write_text(json.dumps(meta))
        self.put(self.week, self.wmetrics, "v3")
        fa.finalize(self.week, self.fields(editorial_reason="r2", previous_revision=prev), "revised")
        self.assertEqual(self.meta(self.week)["original_revision"], orig)

    def test_readback_failure_restores_prior_metadata_and_allows_retry(self):
        fa.finalize(self.week, self.fields())
        prev = self.commit()
        prior = (self.week / "metadata.json").read_bytes()
        self.put(self.week, self.wmetrics, "v2")
        real, calls = fa.write_atomic, []

        def tamper_once(path, text):
            real(path, text)
            if not calls:
                calls.append(1)
                (path.parent / "report.md").write_text("tampered")
        with mock.patch.object(fa, "write_atomic", tamper_once):
            with self.assertRaisesRegex(fa.FinalizeError, "prior metadata restored"):
                fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=prev), "revised")
        self.assertEqual((self.week / "metadata.json").read_bytes(), prior)
        self.put(self.week, self.wmetrics, "v2")
        self.assertEqual(fa.finalize(self.week, self.fields(editorial_reason="r", previous_revision=prev), "revised"), "written")

    def test_files_verified_again_before_replacing(self):
        real = fa.hashes
        changed = {**real(self.week), "report.md": "0" * 64}
        with mock.patch.object(fa, "hashes", side_effect=[real(self.week), changed]):
            with self.assertRaisesRegex(fa.FinalizeError, "nothing written"):
                fa.finalize(self.week, self.fields())
        self.assertFalse((self.week / "metadata.json").exists())

    def test_check_all_reports_partial_archives(self):
        fa.finalize(self.week, self.fields())
        fa.finalize(self.match, self.fields())
        (self.match / "metadata.json").unlink()
        (self.match / "report.md").unlink()
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(fa.main(["--check", "--all", "--root", str(self.root)]), 1)
        self.assertIn("123", err.getvalue())

    def test_missing_metadata_of_tracked_archive_refused(self):
        fa.finalize(self.week, self.fields())
        self.commit()
        (self.week / "metadata.json").unlink()
        self.put(self.week, self.wmetrics, "v2")
        with self.assertRaisesRegex(fa.FinalizeError, "tracked at HEAD"):
            fa.finalize(self.week, self.fields())
        self.assertFalse((self.week / "metadata.json").exists())

    def test_reconstructed_is_verify_only(self):
        for kw in ({"edition": "reconstructed"}, {}):
            with self.assertRaisesRegex(fa.FinalizeError, "only original and revised"):
                fa.finalize(self.week, self.fields(**({"edition": "reconstructed"} if not kw else {})), "reconstructed" if kw else "original")

    def test_idempotent_path_still_validates_fields(self):
        fa.finalize(self.week, self.fields())
        with self.assertRaisesRegex(fa.FinalizeError, "source_revision disagrees"):
            fa.finalize(self.week, self.fields(source_revision="9" * 40))
        with self.assertRaisesRegex(fa.FinalizeError, "knowledge_cutoff disagrees"):
            fa.finalize(self.week, self.fields(knowledge_cutoff="2030-01-01T00:00:00Z"))

    def test_check_requires_edition_fields(self):
        fa.finalize(self.week, self.fields())
        m = self.meta(self.week)
        m["edition"] = "revised"
        (self.week / "metadata.json").write_text(json.dumps(m))
        with self.assertRaisesRegex(fa.FinalizeError, "Revised edition requires"):
            fa.check(self.week)
        with self.assertRaisesRegex(fa.FinalizeError, "Revised edition requires"):
            fa.finalize(self.week, self.fields())

    def test_check_all_reports_missing_metadata(self):
        fa.finalize(self.week, self.fields())
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(fa.main(["--check", "--all", "--root", str(self.root)]), 1)
        self.assertIn("No metadata.json", err.getvalue())
        self.assertIn("123", err.getvalue())

    def test_invalid_match_date_and_error_precedence_match_base(self):
        fa.finalize(self.match, self.fields())
        self.mmetrics["match_date"] = "invalid"
        self.mmetrics["official_result"] = [1, -3]
        self.put(self.match, self.mmetrics, "v1")
        meta = self.meta(self.match)
        meta["sha256"] = fa.hashes(self.match)
        (self.match / "metadata.json").write_text(json.dumps(meta))
        for call in (lambda: collect_matches(self.root / "match-reviews"), lambda: fa.check(self.match)):
            with self.assertRaises((ValueError, fa.FinalizeError)) as cm:
                call()
            self.assertIn("isoformat", str(cm.exception).lower())
            self.assertNotIn("Invalid match score", str(cm.exception))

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
