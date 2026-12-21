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


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.week = self.root / "reports" / "2026-27" / "2026-W50"
        self.match = self.root / "match-reviews" / "2026-27" / "123"
        for f in (self.week, self.match):
            f.mkdir(parents=True)
        self.wmetrics = {
            "source_revision": SRC, "cutoff_exclusive": "2026-12-07",
            "knowledge_cutoff": "2026-12-10T19:00:00+01:00",
            "teams": {TEAM: {"reconstructed_position": 3, "season": {"points": 10, "points_per_match": 2.0}}},
        }
        self.mmetrics = {
            "match_id": "123", "season": "2026-27", "match_date": "2026-12-04", "source_revision": SRC,
            "recording_sha256": REC, "opponent": "Opp", "official_result": [1, 3], "home": True,
            "logged_rallies": 4, "expected_rallies": 5, "analytical_eligibility": {"season_rate_aggregation": False},
        }
        self.put(self.week, self.wmetrics, "v1")
        self.put(self.match, self.mmetrics, "v1")

    def put(self, folder, metrics, body):
        (folder / "metrics.json").write_text(json.dumps(metrics))
        (folder / "report.html").write_text(f"<html>{body}</html>")

    def fields(self, **kw):
        return {"authoring_skill_revision": SKILL_REV, "generated_at": "2026-12-11T10:00:00Z", **kw}

    def git(self, *args):
        r = subprocess.run(
            ["git", "-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=self.root, capture_output=True, text=True, check=True,
        )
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


class FinalizeTests(Base):
    def test_player_cutoff_tracks_value_across_storage_migration_and_withdrawal(self):
        video = self.root / "data/analytics/video"
        legacy = video / "player-analysis/123.json"
        legacy.parent.mkdir(parents=True)
        (video / "reconciliation.json").write_text(json.dumps({
            "matches": [{"match_id": "123", "state": "verified"}]}))
        player = {"evidence_directory": "recordings/player-evidence/2026-27/123",
                  "evidence_revision": None, "count": 1}
        legacy.write_text(json.dumps(player))
        with mock.patch.dict("os.environ", GIT_COMMITTER_DATE="2026-12-05T00:00:00Z"):
            original = self.commit()
        legacy.unlink()
        stats = self.root / "data/2026-27/matches/123/statistics.json"
        stats.parent.mkdir(parents=True)
        player["evidence_directory"] = "data/2026-27/matches/123"
        team = {"source_sha256": REC, "available_at": "2026-12-04T00:00:00Z"}
        doc = {"team": team, "player_inputs": dict.fromkeys(fa.storage.PLAYER_INPUTS)}
        fields = {"evidence_cutoff": "2026-12-06T00:00:00Z", "authoring_skill_revision": original}

        def publish(value):
            stats.write_text(json.dumps({**doc, "player_analysis": value}))
            with mock.patch.dict("os.environ", GIT_COMMITTER_DATE="2026-12-07T00:00:00Z"):
                return self.commit()

        def verify(rev):
            self.put(self.match, {**team, "recording_sha256": REC, "source_revision": rev,
                                  "player_analysis": player}, "review")
            fa.validate_report_source(self.root, self.match, fields)

        verify(publish(player))
        team["coverage"] = 1
        verify(publish(player))
        publish(None)
        with self.assertRaisesRegex(fa.FinalizeError, "unavailable at report cutoff"):
            verify(publish(player))
        player["count"] = 2
        with self.assertRaisesRegex(fa.FinalizeError, "unavailable at report cutoff"):
            verify(publish(player))

    def test_single_pass_pr_accepts_new_and_revised_week_without_hashes_or_md(self):
        for f in (self.week, self.match):
            for file in f.iterdir():
                file.unlink()
        source = self.root / "data/analytics/history/2026-27/2026-W50.json"
        source.parent.mkdir(parents=True)
        snapshot = {k: v for k, v in self.wmetrics.items() if k not in ("source_revision", "knowledge_cutoff")}
        source.write_text(json.dumps(snapshot))
        # Integral decimal normalized to int is accepted.
        self.wmetrics["teams"][TEAM]["season"]["points_per_match"] = 2
        base = self.commit()

        self.wmetrics["source_revision"] = base
        self.put(self.week, self.wmetrics, "original")
        meta = {
            "week": "2026-W50", "edition": "original", "source_revision": base,
            "authoring_skill_revision": base, "generated_at": "2026-12-11T10:00:00Z",
            "knowledge_cutoff": self.wmetrics["knowledge_cutoff"],
        }
        (self.week / "metadata.json").write_text(json.dumps(meta))
        self.commit()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(fa.check_pr(self.root, base), 0)
        self.assertIn("OK report edition reports/2026-27/2026-W50", out.getvalue())

        # Overwriting an existing archive without edition='revised' fails.
        prior = self.git("rev-parse", "HEAD")
        (self.week / "report.html").write_text("<html>edited</html>")
        self.commit()
        with self.assertRaisesRegex(fa.FinalizeError, "edition='revised'"):
            fa.check_pr(self.root, prior)

        # Adding edition='revised' + additive metrics succeeds in one pass.
        self.wmetrics["additional_context"] = {"note": "context"}
        self.put(self.week, self.wmetrics, "revised")
        meta.update(edition="revised", previous_revision=prior, editorial_reason="Independent review")
        (self.week / "metadata.json").write_text(json.dumps(meta))
        self.commit()
        self.assertEqual(fa.check_pr(self.root, prior), 0)

    def test_pr_rejects_missing_fields_and_tampered_metrics(self):
        source = self.root / "data/analytics/history/2026-27/2026-W50.json"
        source.parent.mkdir(parents=True)
        snapshot = {k: v for k, v in self.wmetrics.items() if k not in ("source_revision", "knowledge_cutoff")}
        source.write_text(json.dumps(snapshot))
        for f in (self.week, self.match):
            for file in f.iterdir():
                file.unlink()
        base = self.commit()

        self.wmetrics["source_revision"] = base
        self.put(self.week, self.wmetrics, "original")
        bad_meta = {"week": "2026-W50", "source_revision": base, "knowledge_cutoff": self.wmetrics["knowledge_cutoff"]}
        (self.week / "metadata.json").write_text(json.dumps(bad_meta))
        self.commit()
        with self.assertRaisesRegex(fa.FinalizeError, "needs generated_at"):
            fa.check_pr(self.root, base)

        bad_meta.update(generated_at="2026-12-11T10:00:00Z", authoring_skill_revision=base)
        self.wmetrics["teams"][TEAM]["season"]["points"] = 999
        self.put(self.week, self.wmetrics, "original")
        (self.week / "metadata.json").write_text(json.dumps(bad_meta))
        self.commit()
        with self.assertRaisesRegex(fa.FinalizeError, "differ from pinned league snapshot"):
            fa.check_pr(self.root, base)

    def test_pr_match_validates_pinned_sources_and_player_product(self):
        for f in (self.week, self.match):
            for file in f.iterdir():
                file.unlink()
        fixture = REPO / "scripts/fixtures/player_pilot"
        mid = "999999999"
        folder = self.root / "match-reviews/2099-00" / mid
        video = self.root / "data/analytics/video"
        src = video / "matches" / f"{mid}.json"
        evidence = self.root / "recordings/player-evidence/2099-00" / mid
        export = self.root / "recordings/matches/2099-00" / mid
        for d in (folder, src.parent, evidence, export):
            d.mkdir(parents=True)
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
        manifest["sha256"]["rallies.csv"] = sha(export / "rallies.csv")
        (export / "manifest.json").write_text(json.dumps(manifest))
        match = json.loads((fixture / "match.json").read_bytes())
        match.update(official_result=[3, 0], available_at="2099-09-01T10:00:00Z", match_date="2099-09-01")
        match["source_sha256"] = {name: sha(export / name) for name in ("manifest.json", "rallies.csv")}
        src.write_text(json.dumps(match))
        actions = json.loads((fixture / "actions.json").read_bytes())
        actions["source_sha256"] = {**match["source_sha256"], "match.json": sha(src)}
        (evidence / "player-actions.json").write_text(json.dumps(actions))
        anchors = {"schema_version": "pilot-0.2", "match_id": mid, "sets": {},
                   "source_sha256": {"match.json": sha(src), "rallies.csv": sha(export / "rallies.csv")}}
        (evidence / "anchors.json").write_text(json.dumps(anchors))
        (video / "reconciliation.json").write_text(json.dumps({"matches": [{"match_id": mid, "state": "verified"}]}))

        from analyze_recordings import write_player_products
        self.assertTrue(write_player_products(self.root / "recordings/matches", video, [match]))
        extension = json.loads((video / "player-analysis" / f"{mid}.json").read_bytes())
        base = self.commit()

        metrics = {**match, "source_revision": base, "recording_sha256": match["source_sha256"], "player_analysis": extension}
        self.put(folder, metrics, "review")
        meta = {
            "match_id": mid, "source_revision": base, "recording_sha256": match["source_sha256"],
            "publication_scope": "team_and_hs11_players", "edition": "original",
            "generated_at": "2099-09-02T10:00:00Z", "evidence_cutoff": "2099-09-02T10:00:00Z",
            "authoring_skill_revision": base,
        }
        (folder / "metadata.json").write_text(json.dumps(meta))
        self.commit()
        self.assertEqual(fa.check_pr(self.root, base), 0)

        # Forged player count fails pinned product check.
        metrics["player_analysis"]["players"]["players"][0]["skills"]["serve"]["eligible_attempts"] = 999
        self.put(folder, metrics, "review")
        self.commit()
        with self.assertRaisesRegex(fa.FinalizeError, "independent data product"):
            fa.check_pr(self.root, base)

    def test_pr_match_rejects_held_recording_at_base(self):
        for f in (self.week, self.match):
            for file in f.iterdir():
                file.unlink()
        video = self.root / "data/analytics/video"
        (video / "matches").mkdir(parents=True)
        team = {k: v for k, v in self.mmetrics.items() if k not in ("source_revision", "recording_sha256")}
        team.update(available_at="2026-12-05T10:00:00Z", source_sha256=REC)
        (video / "matches/123.json").write_text(json.dumps(team))
        (video / "reconciliation.json").write_text(json.dumps({"matches": [{"match_id": "123", "state": "verified"}]}))
        rev = self.commit()
        # Hold the match at the PR base commit.
        (video / "reconciliation.json").write_text(json.dumps({"matches": [{"match_id": "123", "state": "pending_review"}]}))
        base = self.commit()
        metrics = {**team, "source_revision": rev, "recording_sha256": REC}
        self.put(self.match, metrics, "review")
        meta = {
            "match_id": "123", "source_revision": rev, "recording_sha256": REC,
            "publication_scope": "team_only", "edition": "original",
            "generated_at": "2026-12-11T10:00:00Z", "evidence_cutoff": "2026-12-10T19:00:00+01:00",
            "authoring_skill_revision": rev,
        }
        (self.match / "metadata.json").write_text(json.dumps(meta))
        self.commit()
        with self.assertRaisesRegex(fa.FinalizeError, "not verified at PR base"):
            fa.check_pr(self.root, base)

    def test_fresh_original_week_and_match_local_cli(self):
        self.assertEqual(fa.finalize(self.week, self.fields(checked_at="2026-12-11T09:00:00Z")), "written")
        self.assertEqual(fa.finalize(self.match, self.fields(evidence_cutoff="2026-12-10T19:00:00+01:00")), "written")
        m = self.meta(self.week)
        self.assertEqual(m["edition"], "original")
        self.assertEqual(m["source_revision"], SRC)
        self.assertNotIn("sha256", m)
        mm = self.meta(self.match)
        self.assertEqual(mm["publication_scope"], "team_only")
        self.assertEqual(mm["recording_sha256"], REC)
        self.assertEqual(collect(self.root / "reports")[0]["week"], "2026-W50")
        self.assertEqual(collect_matches(self.root / "match-reviews")[0]["match_id"], "123")
        # Idempotent rerun does not rewrite.
        with mock.patch.object(fa, "write_atomic", side_effect=AssertionError("rewrote")):
            self.assertEqual(fa.finalize(self.week, self.fields(generated_at="2027-01-01T00:00:00Z")), "unchanged")

    def test_revised_edition_records_previous_revision_and_preserves_original(self):
        fa.finalize(self.week, self.fields())
        orig = self.commit()
        self.put(self.week, self.wmetrics, "v2")
        args = [str(self.week), "--edition", "revised", "--editorial-reason", "why", "--previous-revision", orig,
                "--original-revision", orig, "--authoring-skill-revision", SKILL_REV, "--correction", "one"]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(fa.main(args), 0)
        m = self.meta(self.week)
        self.assertEqual((m["edition"], m["previous_revision"], m["original_revision"]), ("revised", orig, orig))
        self.assertEqual(m["corrections"], ["one"])
        second = self.commit()
        self.put(self.week, self.wmetrics, "v3")
        fa.finalize(self.week, self.fields(editorial_reason="again", previous_revision=second), "revised")
        self.assertEqual(self.meta(self.week)["original_revision"], orig)
        # Disallow modifying existing metric keys on revision.
        third = self.commit()
        self.wmetrics["teams"][TEAM]["season"]["points"] = 99
        self.put(self.week, self.wmetrics, "v4")
        with self.assertRaisesRegex(fa.FinalizeError, "byte-identical"):
            fa.finalize(self.week, self.fields(editorial_reason="x", previous_revision=third), "revised")

    def test_numeric_value_equivalence_and_strictly_additive(self):
        eq = lambda a, b: fa.same_numeric_value(fa._exact_json(a), fa._exact_json(b))
        self.assertTrue(eq('{"x":[1,2.50]}', '{"x":[1.0,2.5]}'))
        self.assertFalse(eq("1", "true"))
        self.assertFalse(eq("0.1234567890123456789", "0.1234567890123456790"))
        old = b'{"a":{"ppm":2.0},"n":1,"b":true}'
        self.assertFalse(fa.strictly_additive(old, b'{"a":{"ppm":2.0},"n":1.0,"b":true,"x":1}'))
        self.assertTrue(fa.strictly_additive(old, b'{"a":{"ppm":2.0},"n":1,"b":true,"x":{"y":[1]}}'))

    def test_check_all_reports_missing_metadata_and_cutoff_mismatch(self):
        fa.finalize(self.week, self.fields())
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(fa.main(["--check", "--all", "--root", str(self.root)]), 1)
        self.assertIn("No metadata.json", err.getvalue())
        self.wmetrics["cutoff_exclusive"] = "2026-12-08"
        self.put(self.week, self.wmetrics, "bad")
        with self.assertRaisesRegex(fa.FinalizeError, "Cutoff mismatch"):
            fa.check(self.week)

    def test_skill_revision_derived_from_git(self):
        fields = {"generated_at": "2026-12-11T10:00:00Z"}
        fa.finalize(self.week, fields, repo=REPO)
        self.assertRegex(self.meta(self.week)["authoring_skill_revision"], r"^[0-9a-f]{40}$")


class TrackedArchiveTests(unittest.TestCase):
    def test_check_all_passes_on_tracked_archives(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(fa.main(["--check", "--all"]), 0)
        self.assertGreaterEqual(out.getvalue().count("OK "), 17)


if __name__ == "__main__":
    unittest.main()
