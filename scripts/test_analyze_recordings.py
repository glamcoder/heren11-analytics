import contextlib
import csv
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from analyze_recordings import FIELDS, FIELDS_V11, validate_match, build, season_summary


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.folder = self.root / "matches" / "2026-27" / "2017651"
        self.folder.mkdir(parents=True)
        self.data = {"results": [{"url": "https://api.nevobo.nl/permalink/wedstrijd/2017651", "date": "2026-11-20T21:15:00+01:00",
            "home": "vv Jonas HS 4", "away": "Spaarnestad HS 11", "home_sets": 1, "away_sets": 3,
            "set_scores": [[24, 26], [16, 25], [25, 17], [23, 25]]}]}
        self.meta = {"schema_version": "1.0", "season": "2026-27", "nevobo_match_id": "2017651", "overlay_game_id": None,
                   "match_date": "2026-11-20", "team": "Spaarnestad HS 11", "opponent": "vv Jonas HS 4", "status": "finalized",
                   "available_at": "2026-12-10T12:00:00+01:00", "approved_for_publication": True,
                   "official_set_scores": [[26, 24], [25, 16], [17, 25], [25, 23]],
                   "videos": [{"video_id": "part1", "duration_seconds": 500}, {"video_id": "part2", "duration_seconds": 500}]}
        self.rows = [
            self.row(1, 1, "part1", 0, 0, "us", "them"),
            self.row(1, 2, "part1", 1, 0, "us", "us"),
            self.row(4, 42, "part2", 19, 22, "us", "them"),
            self.row(4, 43, "part2", 20, 22, "us", "us"),
            self.row(4, 48, "part2", 24, 23, "us", "unknown")]
        self.save()

    def row(self, s, n, vid, u, t, winner, serving):
        return dict(zip(FIELDS, [s, n, vid, n * 3, n * 3 + 1, u, t, u + (winner == "us"), t + (winner == "them"),
          serving, "unknown" if serving == "unknown" else "observed", winner, "unknown", "unknown", "high", "unknown", "high", "full"]))

    def save(self):
        with (self.folder / "rallies.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader(); w.writerows(self.rows)
        (self.folder / "observations.json").write_text("[]\n")
        self.rehash()

    def rehash(self):
        self.meta["sha256"] = {n: hashlib.sha256((self.folder / n).read_bytes()).hexdigest() for n in ("rallies.csv", "observations.json")}
        (self.folder / "manifest.json").write_text(json.dumps(self.meta))

    def upgrade(self):
        self.meta["schema_version"] = "1.1"
        for r in self.rows:
            r.update(review_status="not_reviewed", t_score_change="", phase="unknown", phase_confidence="unknown")
        self.save_v11()

    def save_v11(self):
        with (self.folder / "rallies.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS_V11); w.writeheader(); w.writerows(self.rows)
        self.rehash()

    def restrict(self, eligible=False):
        self.upgrade()
        self.meta["schema_version"] = "1.2"
        self.meta["analytical_eligibility"] = {"score_flow": True, "season_rate_aggregation": eligible,
                                               "technical_observations": False, "reason": "Synthetic"}
        self.save_v11()

    def check(self):
        return validate_match(self.folder, self.data, self.root / "overlay", public=True)

    def test_observed_chronology_and_validation_errors(self):
        self.restrict(eligible=True)
        scores = [[25, 17], [26, 24], [17, 25], [25, 23]]
        self.rows[1]["video_id"] = "part2"
        self.save_v11()
        self.meta["observed_chronology"] = {"set_scores": scores, "overlay_sha256": None,
            "rallies_sha256": self.meta["sha256"]["rallies.csv"], "reason": "Reviewed video chronology"}
        self.rehash()
        r = self.check()
        self.assertEqual((r["official_set_scores"], r["observed_set_scores"], r["expected_rallies"]),
                         ([[26, 24], [25, 16], [17, 25], [25, 23]], scores, 182))
        self.assertEqual([x["serving"] for x in r["sets"][0]["score_timeline"]], ["them", "us"])
        self.assertTrue(r["analytical_eligibility"]["season_rate_aggregation"])

        overlay = self.root / "overlay"
        overlay.mkdir()
        path = overlay / "game-99.json"
        game = {"id": 99, "home": {"name": "vv Jonas HS 4"}, "guest": {"name": "Spaarnestad HS 11"},
                "start": "2026-11-20T21:15:00+01:00", "sets": [{"score": x[::-1]} for x in scores]}
        path.write_text(json.dumps(game))
        self.meta["overlay_game_id"] = 99
        self.meta["observed_chronology"]["overlay_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.rehash()
        self.assertEqual(self.check()["overlay_status"], "score_conflict")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(build(self.root / "matches", self.root / "out", self.data, overlay)["status"], "ok")
        path.write_text(json.dumps(game) + "\n")
        with contextlib.redirect_stdout(io.StringIO()):
            status = build(self.root / "matches", self.root / "out", self.data, overlay)
        self.assertIn("2017651:decision_stale", status["blocking"])
        self.assertFalse((self.root / "out" / "matches" / "2017651.json").exists())

        path.write_text(json.dumps(game))
        self.meta["observed_chronology"]["rallies_sha256"] = "0" * 64
        self.rehash()
        with self.assertRaisesRegex(ValueError, "source changed"):
            self.check()
        self.meta["observed_chronology"].update(
            rallies_sha256=self.meta["sha256"]["rallies.csv"],
            set_scores=[[24, 26], [25, 16], [17, 25], [25, 23]], overlay_sha256=None)
        self.meta["overlay_game_id"] = None
        self.rehash()
        with self.assertRaisesRegex(ValueError, "winner/count"):
            self.check()

        cases = (
            ("extra_field", lambda: (
                (self.folder / "rallies.csv").write_text(
                    (self.folder / "rallies.csv").read_text() + ",".join(str(self.rows[-1][k]) for k in FIELDS) + ",extra\n"),
                self.rehash()), "Malformed CSV"),
            ("hash_mismatch", lambda: (self.folder / "observations.json").write_text("[ ]"), "hash mismatch"),
            ("invalid_identity", lambda: (self.meta.__setitem__("opponent", "wrong"), self.save()), "identity"),
            ("gap_reverse", lambda: (
                self.rows.__setitem__(-1, dict(self.row(4, 47, "part2", 23, 23, "them", "unknown"), score_them_after=24)),
                self.save()), None),
            ("unreviewed_phase", lambda: (
                self.upgrade(), self.rows[0].update(phase="transition", phase_confidence="medium"), self.save_v11()), "Unreviewed"),
            ("timestamp_beyond", lambda: (
                self.upgrade(), self.rows[0].__setitem__("t_score_change", "501"), self.save_v11()), "beyond video"),
            ("timestamp_order", lambda: (
                self.upgrade(), self.rows[0].__setitem__("t_score_change", "20"),
                self.rows[1].__setitem__("t_score_change", "10"), self.save_v11()), "reversed"),
        )
        for name, mutate, pattern in cases:
            with self.subTest(case=name):
                self.setUp()
                mutate()
                with (self.assertRaisesRegex(ValueError, pattern) if pattern else self.assertRaises(ValueError)):
                    self.check()

    def test_rally_math_v11_and_v12_restriction(self):
        r = self.check()
        self.assertEqual((r["official_result"], r["expected_rallies"], r["missing_rallies"]), ([3, 1], 181, 176))
        self.assertEqual((r["sets"][3]["gaps"], r["late"]["won"], r["close_late"]["won"]), ([[1, 41], [44, 47]], 3, 2))
        self.assertEqual((r["sideout"]["attempts"], r["breakpoint"]["attempts"]), (2, 2))

        out = self.root / "out"
        build(self.root / "matches", out, self.data, self.root / "overlay")
        before = {str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*.json")}
        build(self.root / "matches", out, self.data, self.root / "overlay")
        self.assertEqual(before, {str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*.json")})

        self.upgrade()
        self.rows[0].update(review_status="reviewed", phase="transition", phase_confidence="medium", t_score_change="5")
        self.rows[1].update(review_status="reviewed", phase="unknown", visibility="partial")
        self.save_v11()
        v11 = self.check()
        self.assertEqual(v11["technical_review"]["reviewed"], 2)
        self.assertEqual((v11["rally_phases"]["us:transition"], v11["score_timestamp_coverage"]["won"]), (1, 1))

        self.meta["schema_version"] = "1.2"
        self.save_v11()
        with self.assertRaisesRegex(ValueError, "requires analytical eligibility"):
            self.check()
        self.restrict(eligible=False)
        restricted = self.check()
        self.assertEqual((restricted["rate_scope"], restricted["sideout"]), ("restricted_sample", None))
        self.assertEqual(restricted["observed_subset_rates"]["sideout"]["attempts"], 2)
        self.assertEqual(season_summary([r, restricted])["excluded_match_ids"], ["2017651"])
        self.assertEqual(season_summary([restricted])["sideout"]["attempts"], 0)
        build(self.root / "matches", out, self.data, self.root / "overlay")
        current = json.loads((out / "current.json").read_text())
        self.assertEqual((current["reviewed_matches"], current["rate_eligible_matches"]), (1, 0))
        self.assertIsNone(current["matches"][0]["sideout"])

        self.meta["analytical_eligibility"]["season_rate_aggregation"] = "false"
        self.save_v11()
        with self.assertRaisesRegex(ValueError, "must be booleans"):
            self.check()
        self.meta["analytical_eligibility"]["season_rate_aggregation"] = False
        self.meta["approved_for_publication"] = False
        self.save_v11()
        build(self.root / "matches", out, self.data, self.root / "overlay")
        self.assertFalse((out / "matches" / "2017651.json").exists())
        self.assertEqual(json.loads((out / "coverage.json").read_text())["reviewed_matches"], 0)


TEAM_NAME = "Spaarnestad HS 11"
REPO = Path(__file__).resolve().parent.parent
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "recordings_v12"


class ReconciliationTests(unittest.TestCase):
    """Run the real pipeline on a temp copy of the repository's evidence and inject source faults."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        shutil.copytree(FIXTURE / "matches", self.dir / "matches")
        shutil.copytree(FIXTURE / "overlay", self.dir / "overlay")
        self.data = json.loads((FIXTURE / "normalized.json").read_text(encoding="utf-8"))
        self.out = self.dir / "out"
        self.run_build()
        self.base = self.snapshot()

    def run_build(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return build(self.dir / "matches", self.out, self.data, self.dir / "overlay")

    def snapshot(self):
        return {str(p.relative_to(self.out)): p.read_bytes() for p in sorted(self.out.rglob("*")) if p.is_file()}

    def load(self, rel):
        return json.loads((self.out / rel).read_text(encoding="utf-8"))

    def rec(self, mid):
        return {r["match_id"]: r for r in self.load("reconciliation.json")["matches"]}[mid]

    def manifest(self, mid):
        return next((self.dir / "matches").glob(f"*/{mid}/manifest.json"))

    def official(self, mid):
        return next(m for m in self.data["results"] if m["url"].rstrip("/").endswith(mid))

    def correct_official(self, mid):
        m = self.official(mid)
        for sc in m["set_scores"]:
            lo = 0 if sc[0] < sc[1] else 1
            if max(sc) == 25 and abs(sc[0] - sc[1]) >= 3:
                sc[lo] -= 1
                return
        self.fail("no adjustable set")

    def overlay_file(self, gid):
        return self.dir / "overlay" / f"game-{gid}.json"

    def edit_overlay(self, gid, fn):
        g = json.loads(self.overlay_file(gid).read_text(encoding="utf-8"))
        fn(g)
        self.overlay_file(gid).write_text(json.dumps(g), encoding="utf-8")

    def edit_manifest(self, mid, fn):
        p = self.manifest(mid)
        m = json.loads(p.read_text(encoding="utf-8"))
        fn(m)
        p.write_text(json.dumps(m, indent=2), encoding="utf-8")

    def overlay_sha(self, gid):
        return hashlib.sha256(self.overlay_file(gid).read_bytes()).hexdigest()

    def conflict_2017479(self):
        def f(g):
            g["sets"][0]["score"] = [g["sets"][0]["score"][0] + 1, g["sets"][0]["score"][1]]
        self.edit_overlay(16, f)

    def decision_body(self, decision):
        m = json.loads(self.manifest("2017479").read_text(encoding="utf-8"))
        return {"kind": "overlay_conflict", "overlay_sha256": self.overlay_sha(16),
                "rallies_sha256": m["sha256"]["rallies.csv"], "official_set_scores": m["official_set_scores"],
                "decision": decision, "reason": "Reviewed against recording"}

    def decide(self, decision, sha=None, **extra):
        self.edit_manifest("2017479", lambda m: m.update(reconciliation_decisions=[
            dict(self.decision_body(decision), overlay_sha256=sha or self.overlay_sha(16), **extra)]))

    def assertOthersIdentical(self, changed):
        now = self.snapshot()
        for k, v in self.base.items():
            if k in {f"matches/{c}.json" for c in changed}:
                continue
            if k in ("coverage.json", "current.json", "reconciliation.json", "opponents.json"):
                continue
            self.assertEqual(now.get(k), v, k)

    def run_cli(self, *extra, data=None):
        if data is None:
            data = self.dir / "data.json"
            data.write_text(json.dumps(self.data))
        cmd = [sys.executable, str(REPO / "scripts" / "analyze_recordings.py"), "--data", str(data),
               "--overlay", str(self.dir / "overlay")] + list(extra)
        return subprocess.run(cmd, capture_output=True, text=True)

    def test_official_correction_overlay_conflict_and_strict_exit(self):
        r = self.load("reconciliation.json")
        self.assertEqual((r["status"], r["blocking"]), ("ok", []))
        self.assertEqual({x["state"] for x in r["matches"]}, {"verified"})
        row = self.official("2017479")
        want = hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        self.assertEqual(self.rec("2017479")["official_record_sha256"], want)

        # Strict CLI exit code 0 when ok, 3 on official correction attention.
        original = json.loads(json.dumps(self.data))
        data = self.dir / "data.json"
        cmd = [sys.executable, str(REPO / "scripts" / "analyze_recordings.py"), "--root", str(self.dir / "matches"),
               "--out", str(self.out), "--data", str(data), "--overlay", str(self.dir / "overlay"), "--strict"]
        data.write_text(json.dumps(self.data))
        self.assertEqual(subprocess.run(cmd, capture_output=True, text=True).returncode, 0)
        self.correct_official("2017464")
        data.write_text(json.dumps(self.data))
        bad = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(bad.returncode, 3)
        self.assertFalse((self.out / "matches" / "2017464.json").exists())
        self.assertEqual(self.rec("2017464")["reasons"], ["official_changed"])
        self.assertOthersIdentical({"2017464"})
        self.data = original
        self.run_build()
        self.assertEqual(self.snapshot(), self.base)

        # Overlay placeholder ignored; conflict holds match out of outputs and season metrics.
        self.edit_overlay(16, lambda g: g["sets"].append({"score": [0, 0], "events": []}))
        self.run_build()
        self.assertEqual(self.rec("2017479")["state"], "verified")
        self.overlay_file(16).write_bytes((FIXTURE / "overlay" / "game-16.json").read_bytes())
        self.conflict_2017479()
        self.assertEqual(self.run_build()["status"], "attention")
        self.assertEqual((self.rec("2017479")["state"], self.rec("2017479")["reasons"]), ("pending_review", ["overlay_conflict"]))
        self.assertFalse((self.out / "matches" / "2017479.json").exists())
        sm = self.load("current.json")["season_metrics"]["2026-27"]
        self.assertNotIn("2017479", sm["contributing_match_ids"] + sm["excluded_match_ids"])
        self.overlay_file(16).write_bytes((FIXTURE / "overlay" / "game-16.json").read_bytes())

        # Consolidated v2 layout writes statistics.json and omits matches/ under default output.
        data_dir = self.dir / "data"
        data_dir.mkdir()
        (data_dir / "layout.json").write_text(json.dumps({"version": 2}))
        (data_dir / "normalized.json").write_text(json.dumps(self.data))
        shutil.copytree(self.dir / "overlay", data_dir / "overlay")
        for season in (self.dir / "matches").iterdir():
            shutil.copytree(season, data_dir / season.name / "matches")
        default_out = data_dir / "analytics/video"
        res = subprocess.run([sys.executable, str(REPO / "scripts/analyze_recordings.py"),
                              "--root", str(self.dir / "recordings/matches"), "--out", str(default_out), "--strict"],
                             cwd=self.dir, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertFalse((default_out / "matches").exists())
        self.assertEqual((default_out / "current.json").read_bytes(), self.base["current.json"])
        for stat in data_dir.glob("*/matches/*/statistics.json"):
            self.assertEqual(json.loads(stat.read_text())["team"]["match_id"], stat.parent.name)

    def test_decisions_and_source_faults_fail_closed(self):
        original_overlay = self.overlay_file(16).read_bytes()
        self.conflict_2017479()
        self.decide("restrict_rates")
        self.run_build()
        self.assertEqual(self.rec("2017479")["state"], "verified")
        self.assertIsNone(self.load("matches/2017479.json")["sideout"])
        self.assertIn("2017479", self.load("current.json")["season_metrics"]["2026-27"]["excluded_match_ids"])

        # Overlay agreeing again cannot silently lift a prior decision.
        self.overlay_file(16).write_bytes(original_overlay)
        self.run_build()
        self.assertEqual(self.rec("2017479")["reasons"], ["decision_stale"])

        self.conflict_2017479()
        self.decide("retain_eligibility")
        self.run_build()
        self.assertTrue(self.load("matches/2017479.json")["analytical_eligibility"]["season_rate_aggregation"])
        for patch in ({"sha": "0" * 64}, {"rallies_sha256": "1" * 64}, {"official_set_scores": [[25, 1]]}):
            self.decide("retain_eligibility", **patch)
            self.run_build()
            self.assertEqual(self.rec("2017479")["state"], "pending_review")

        good = dict(self.decision_body("restrict_rates"), overlay_sha256="a" * 64, reason="ok")
        for bad in (dict(good, kind="other"), dict(good, decision="ignore"), dict(good, extra=1),
                    dict(good, reason=" "), dict(good, overlay_sha256="zz")):
            with self.subTest(bad=bad):
                self.edit_manifest("2017479", lambda m: m.update(reconciliation_decisions=[bad]))
                self.run_build()
                self.assertEqual((self.rec("2017479")["state"], self.rec("2017479")["reasons"]), ("invalid", ["export_invalid"]))

        # Overlay faults and unreadable official feed fail closed.
        self.edit_manifest("2017479", lambda m: m.pop("reconciliation_decisions", None))
        self.edit_overlay(16, lambda g: g.update(home=g["guest"], guest=g["home"]))
        self.run_build()
        self.assertEqual(self.rec("2017479")["reasons"], ["overlay_identity_mismatch"])
        self.overlay_file(16).write_bytes(original_overlay)
        self.edit_overlay(16, lambda g: g["sets"][0].__setitem__("score", [25.0, 20.0]))
        self.run_build()
        self.assertEqual(self.rec("2017479")["reasons"], ["overlay_malformed"])
        self.overlay_file(16).unlink()
        self.run_build()
        self.assertEqual(self.rec("2017479")["reasons"], ["overlay_missing"])
        self.overlay_file(16).write_bytes(original_overlay)

        bad_feed = self.dir / "bad.json"
        for content in (None, "{not json", "[]"):
            if content is None:
                bad_feed.unlink(missing_ok=True)
            else:
                bad_feed.write_text(content)
            r = self.run_cli("--root", str(self.dir / "matches"), "--out", str(self.out), data=bad_feed)
            self.assertEqual(r.returncode, 1)
            self.assertIn("feed_unreadable", self.load("reconciliation.json")["blocking"])
            self.assertEqual(list((self.out / "matches").glob("*.json")), [])

    def test_privacy_no_leaks_and_check_mode(self):
        obs = next((self.dir / "matches").glob("*/2017651/observations.json"))
        orig_obs = obs.read_bytes()
        obs.write_text("[ ]\n")
        res = self.run_build()
        self.assertEqual((self.rec("2017651")["state"], self.rec("2017651")["reasons"]), ("invalid", ["export_invalid"]))
        self.assertFalse((self.out / "matches" / "2017651.json").exists())
        self.assertIn("2017651:export_invalid", res["blocking"])
        obs.write_bytes(orig_obs)

        csv_marker, man_marker, reason_marker = "LEAK-MARKER-ABC", "SECRET-MARKER-XYZ", "REASON-TEXT-MARKER"
        csv_path = next((self.dir / "matches").glob("*/2017651/rallies.csv"))
        lines = csv_path.read_text(encoding="utf-8").split("\n")
        cells = lines[1].split(","); cells[0] = csv_marker; lines[1] = ",".join(cells)
        csv_path.write_text("\n".join(lines), encoding="utf-8")
        self.edit_manifest("2017651", lambda m: m["sha256"].update({"rallies.csv": hashlib.sha256(csv_path.read_bytes()).hexdigest()}))
        self.conflict_2017479()
        self.decide("restrict_rates", reason=reason_marker)
        self.run_build()
        self.assertEqual(self.rec("2017651")["detail"], "Malformed export (ValueError)")
        applied = self.rec("2017479")["decision_applied"]
        self.assertEqual(applied["reason_sha256"], hashlib.sha256(reason_marker.encode()).hexdigest())
        self.edit_manifest("2017479", lambda m: m.update(official_set_scores={"note": man_marker}, overlay_game_id=man_marker))
        self.run_build()
        for rel, raw in self.snapshot().items():
            for marker in (csv_marker, man_marker, reason_marker):
                self.assertNotIn(marker.encode(), raw, f"{marker} in {rel}")

        self.setUp()
        folder = next((self.dir / "matches").glob("*/2017479"))
        self.assertEqual(self.run_cli("--check", str(folder)).returncode, 0)
        self.conflict_2017479()
        bad = self.run_cli("--check", str(folder))
        self.assertEqual(bad.returncode, 3)
        out = json.loads(bad.stdout)
        self.assertEqual((out["reconciliation"]["state"], out["effective_rate_eligibility"], out["sideout"]),
                         ("pending_review", False, None))


if __name__ == "__main__":
    unittest.main()
