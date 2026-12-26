import contextlib
import hashlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import authoring_bundle
from authoring_bundle import main
from analyze_recordings import RATE_KEYS

SEASON, WEEK, BOUND = "2026-27", "2026-W50", "2026-12-07"
CUTOFF = "2026-12-10T22:50:21+01:00"
HEAD_SHA = "a" * 40


def ratio(won, attempts):
    return {"won": won, "attempts": attempts, "rate": round(won / attempts, 4) if attempts else None}


def make_match(mid, date="2026-11-20", available="2026-11-21T10:00:00+01:00", eligible=True, won=3, attempts=5, season=SEASON):
    st = {k: ratio(won, attempts) for k in RATE_KEYS}
    timeline = [{"rally": i + 1, "before": [i, 0], "after": [i + 1, 0], "serving": "us"} for i in range(3)]
    st.update(outcomes={"us:kill": 1}, outcome_confidence={"unknown": 1}, rally_phases={"us:serve": 1},
              phase_confidence={"unknown": 1}, review_scope={"reviewed": 1}, score_update_timestamps=3,
              score_timeline=timeline, set=1, official_score=[25, 20], logged_rallies=3, missing_rallies=0, gaps=[])
    return {"match_id": mid, "season": season, "match_date": date, "opponent": "Opponent", "available_at": available,
            "analytical_eligibility": {"season_rate_aggregation": eligible, "technical_observations": False},
            "logged_rallies": 10, "expected_rallies": 12, "sets": [st],
            "sideout": ratio(won, attempts), "breakpoint": ratio(won, attempts)}


def make_repo(tmp, matches, states=None, recording_blocking=(), snapshot=True, checked_at=CUTOFF):
    root = Path(tmp)
    video = root / "data/analytics/video"
    (video / "matches").mkdir(parents=True)
    for m in matches:
        (video / "matches" / f"{m['match_id']}.json").write_text(json.dumps(m))
    states = states or {}
    (video / "reconciliation.json").write_text(json.dumps({"status": "ok", "matches": [
        {"match_id": m["match_id"], "state": states.get(m["match_id"], "verified")} for m in matches]}))
    (video / "current.json").write_text(json.dumps({"season_metrics": {}}))
    (root / "data/analytics/current.json").write_text(json.dumps({"completed_matches": 1}))
    snap = f"data/analytics/history/{SEASON}/{WEEK}.json"
    if snapshot:
        (root / snap).parent.mkdir(parents=True)
        (root / snap).write_text(json.dumps({"cutoff_exclusive": BOUND}))
    readiness = {"schema_version": "1.0", "checked_at": checked_at, "report_week": WEEK, "ready": not recording_blocking,
                 "blocking": list(recording_blocking), "warnings": [], "fresh_until": "2026-12-12T03:50:21+00:00",
                 "last_successful_fetch_at": "2026-12-10T21:50:21+00:00", "source_revision": HEAD_SHA,
                 "snapshot": {"path": snap, "exists": snapshot, "cutoff_exclusive": BOUND if snapshot else None}}
    (root / "data/readiness.json").write_text(json.dumps(readiness))
    return root


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = main(list(args))
        except SystemExit as ex:
            rc = ex.code
    return rc, out.getvalue(), err.getvalue()


def generate(root, cutoff=CUTOFF, bound=BOUND, week=WEEK):
    rc, _, err = run("--root", str(root), "--season", SEASON, "--report-week", week,
                     "--match-date-before", bound, "--cutoff", cutoff)
    assert rc == 0, err
    return json.loads((root / f"data/authoring/{SEASON}/{week}.json").read_text())


class BundleTests(unittest.TestCase):
    def repo(self, matches, **kw):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return make_repo(tmp.name, matches, **kw)

    def test_scoping_restriction_and_reconciliation_isolation(self):
        old_backlog = make_match("1", date="2026-10-03", available="2026-12-09T09:00:00+01:00")
        sunday = make_match("2", date="2026-12-06")
        monday = make_match("3", date="2026-12-07")
        late = make_match("4", date="2026-12-01", available="2026-12-10T23:30:00+01:00")
        other = make_match("5", season="2025-26")
        root = self.repo([old_backlog, sunday, monday, late, other])
        b = generate(root, cutoff="2026-12-10T12:00:00+01:00")
        self.assertEqual(sorted(b["match_insights"]), ["1", "2"])
        self.assertEqual((b["excluded"]["3"], b["excluded"]["4"]), (["match_date_not_before_bound"], ["available_at_after_cutoff"]))
        self.assertNotIn("5", b["excluded"])
        self.assertEqual(list(generate(root, cutoff="2026-12-08T12:00:00+01:00")["match_insights"]), ["2"])

        bad_flag = make_match("2")
        bad_flag["analytical_eligibility"]["season_rate_aggregation"] = "false"
        root = self.repo([make_match("1"), bad_flag, make_match("3", eligible=False), make_match("4"), make_match("5")],
                         states={"4": "pending_review", "5": "invalid"},
                         recording_blocking=["recording_reconciliation_attention", "stale_fetch"])
        b = generate(root)
        self.assertEqual(b["recording"], {"status": "ok", "blocking": ["recording_reconciliation_attention"]})
        self.assertEqual(b["aggregate"]["contributing"], ["1"])
        for mid in ("2", "3"):
            self.assertFalse(b["match_insights"][mid]["rate_eligible"])
            self.assertNotIn("by_score_phase", b["match_insights"][mid]["insights"])
        self.assertEqual((b["excluded"]["4"], b["excluded"]["5"]), (["reconciliation_not_verified"], ["reconciliation_not_verified"]))

        blocked = self.repo([make_match("1")], recording_blocking=["artifact_stale:data/analytics/video/matches/1.json"])
        self.assertEqual(generate(blocked)["recording"]["status"], "blocked")
        league_only = self.repo([make_match("1")], recording_blocking=["artifact_missing:data/normalized.json"])
        self.assertEqual(generate(league_only)["recording"]["status"], "ok")

        # Malformed inputs and invalid CLI params fail closed.
        bad_root = self.repo([make_match("1"), make_match("2"), make_match("3", eligible=False)])
        (bad_root / "data/analytics/video/matches/2.json").write_text("{not json")
        m3 = make_match("3", eligible=False); del m3["sets"][0]["score_timeline"]
        (bad_root / "data/analytics/video/matches/3.json").write_text(json.dumps(m3))
        b = generate(bad_root)
        self.assertEqual((list(b["match_insights"]), b["excluded"]["2"][-1], b["excluded"]["3"][-1]),
                         (["1"], "match_file_malformed", "match_file_malformed"))
        self.assertEqual(run("--root", str(bad_root), "--season", SEASON, "--report-week", WEEK,
                             "--match-date-before", BOUND, "--cutoff", "2026-12-10T22:50:21")[0], 2)

    def test_determinism_hash_invalidation_and_player_staleness(self):
        root = self.repo([make_match("1"), make_match("2", eligible=False)])
        target = root / f"data/authoring/{SEASON}/{WEEK}.json"
        generate(root)
        first = target.read_bytes()
        generate(root)
        self.assertEqual(first, target.read_bytes())
        self.assertEqual(run("--root", str(root), "--check", str(target))[0], 0)

        b = json.loads(first); b["tools"][0]["sha256"] = "0" * 64
        target.write_text(authoring_bundle.render(b))
        rc, _, err = run("--root", str(root), "--check", str(target))
        self.assertEqual(rc, 1)
        self.assertIn("tool changed: scripts/authoring_bundle.py", err)

        generate(root)
        (root / "data/analytics/video/matches/1.json").write_text(json.dumps(make_match("1", won=4)))
        rc, _, err = run("--root", str(root), "--check", str(target))
        self.assertEqual(rc, 1)
        self.assertIn("input changed: data/analytics/video/matches/1.json", err)

        # Removing player input invalidates bundle while preserving team match.
        team = make_match("1")
        p_root = self.repo([team])
        (p_root / "data/layout.json").write_text("{}")
        (p_root / "data/analytics/video/matches/1.json").unlink()
        folder = p_root / "data" / SEASON / "matches/1"
        folder.mkdir(parents=True)
        actions = folder / "player-actions.json"; actions.write_bytes(b"{}")
        (folder / "manifest.json").write_bytes(b"{}")
        digest = hashlib.sha256(b"{}").hexdigest()
        team["source_sha256"] = {"manifest.json": digest}
        (folder / "statistics.json").write_text(json.dumps({
            "team": team, "player_analysis": {"players": {}},
            "player_inputs": {"player-actions.json": digest, "anchors.json": None, "roster.json": None}}))
        self.assertEqual(run("--root", str(p_root), "--from-readiness")[0], 0)
        self.assertEqual(run("--root", str(p_root), "--check-latest")[0], 0)
        actions.unlink()
        self.assertEqual(run("--root", str(p_root), "--check-latest")[0], 1)
        bundle = generate(p_root)
        self.assertEqual(bundle["aggregate"]["contributing"], ["1"])
        self.assertEqual(bundle["recording"]["blocking"], [f"player_inputs_stale:data/{SEASON}/matches/1/statistics.json"])

    def test_scorecard_fallback_and_from_readiness(self):
        m = make_match("1", eligible=False)
        m.update(home=True, overlay_game_id=17)
        m["sets"][0]["missing_rallies"] = 1
        g = {"id": 17, "status": "finished", "end": "2026-11-20T22:00:00Z", "sets": [
            {"number": 1, "history": "full", "score": [4, 0],
             "events": [{"type": "point", "team": "home", "score": [n, 0], "offsetMs": n} for n in range(1, 5)]}]}
        raw = json.dumps(g).encode()
        m["inputs"] = {"overlay_sha256": hashlib.sha256(raw).hexdigest()}
        root = self.repo([m])
        path = root / "data/overlay/game-17.json"
        path.parent.mkdir(parents=True)
        path.write_bytes(raw)
        b = generate(root)
        self.assertEqual(b["match_insights"]["1"]["insights"]["sets"][0]["scorecard"]["scorecard_final"], [4, 0])
        path.write_bytes(raw + b" ")
        self.assertEqual(run("--root", str(root), "--check", str(root / f"data/authoring/{SEASON}/{WEEK}.json"))[0], 1)
        self.assertNotIn("scorecard", generate(root)["match_insights"]["1"]["insights"]["sets"][0])

        r_root = self.repo([make_match("1")])
        self.assertEqual(run("--root", str(r_root), "--from-readiness")[0], 0)
        self.assertEqual(run("--root", str(r_root), "--check-latest")[0], 0)
        generate(r_root, cutoff="2026-12-10T00:00:00+01:00")
        self.assertEqual(run("--root", str(r_root), "--check-latest")[0], 1)
        no_snap = self.repo([make_match("1")], snapshot=False)
        rc, out, _ = run("--root", str(no_snap), "--from-readiness")
        self.assertEqual((rc, "SKIPPED" in out), (0, True))
        self.assertEqual(run("--root", str(self.repo([make_match("1")], checked_at="2026-12-10T22:50:21")), "--from-readiness")[0], 2)

    def test_output_path_and_symlink_guards(self):
        root = self.repo([make_match("1")])
        before = (root / "data/readiness.json").read_bytes()
        for rel in ("data/readiness.json", "data/analytics/video/matches/1.json", "scripts/../data/readiness.json",
                    "DATA/readiness.json", "data/AUTHORING_x.json", "x.json", "data/authoring"):
            rc, _, _ = run("--root", str(root), "--from-readiness", "--out", str(root / rel))
            self.assertEqual(rc, 2, rel)
        self.assertEqual((root / "data/readiness.json").read_bytes(), before)
        self.assertEqual(run("--root", str(root), "--from-readiness", "--out", str(root / "data/authoring/x/y.json"))[0], 0)

        sym_root = self.repo([make_match("1")])
        (sym_root / "data/authoring").symlink_to(sym_root / "data/analytics")
        self.assertEqual(run("--root", str(sym_root), "--from-readiness")[0], 2)

        sym_sub = self.repo([make_match("1")])
        (sym_sub / "elsewhere").mkdir()
        (sym_sub / "data/authoring").mkdir()
        (sym_sub / "data/authoring" / SEASON).symlink_to(sym_sub / "elsewhere", target_is_directory=True)
        self.assertEqual(run("--root", str(sym_sub), "--from-readiness")[0], 2)
        self.assertFalse(list((sym_sub / "elsewhere").iterdir()))


if __name__ == "__main__":
    unittest.main()
