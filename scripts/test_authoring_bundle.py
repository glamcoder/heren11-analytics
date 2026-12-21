import contextlib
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

REPO = Path(__file__).resolve().parent.parent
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
    rc, out, err = run("--root", str(root), "--season", SEASON, "--report-week", week,
                       "--match-date-before", bound, "--cutoff", cutoff)
    assert rc == 0, err
    return json.loads((root / f"data/authoring/{SEASON}/{week}.json").read_text())


class BundleTests(unittest.TestCase):
    def repo(self, matches, **kw):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return make_repo(tmp.name, matches, **kw)

    def test_player_input_removal_invalidates_bundle_but_preserves_team(self):
        import hashlib
        team = make_match("1")
        root = self.repo([team])
        (root / "data/layout.json").write_text("{}")
        (root / "data/analytics/video/matches/1.json").unlink()
        folder = root / "data" / SEASON / "matches/1"
        folder.mkdir(parents=True)
        actions = folder / "player-actions.json"
        actions.write_bytes(b"{}")
        (folder / "manifest.json").write_bytes(b"{}")
        digest = hashlib.sha256(b"{}").hexdigest()
        team["source_sha256"] = {"manifest.json": digest}
        doc = {"team": team, "player_analysis": {"players": {}},
               "player_inputs": {"player-actions.json": digest, "anchors.json": None, "roster.json": None}}
        (folder / "statistics.json").write_text(json.dumps(doc))
        args = ("--root", str(root))
        self.assertEqual(run(*args, "--from-readiness")[0], 0)
        self.assertEqual(run(*args, "--check-latest")[0], 0)
        actions.unlink()
        self.assertEqual(run(*args, "--check-latest")[0], 1)
        bundle = generate(root)
        code = f"player_inputs_stale:data/{SEASON}/matches/1/statistics.json"
        self.assertEqual(bundle["recording"], {"status": "ok", "blocking": [code]})
        self.assertEqual(bundle["aggregate"]["contributing"], ["1"])
        self.assertEqual(authoring_bundle.recording_blocking({"blocking": [code]}), [code])

    def test_historical_cutoff_excludes_later_availability(self):
        root = self.repo([make_match("1"), make_match("2", available="2026-12-09T00:00:00+01:00")])
        b = generate(root, cutoff="2026-12-01T00:00:00+01:00")
        self.assertEqual(list(b["match_insights"]), ["1"])
        self.assertEqual(b["excluded"]["2"], ["available_at_after_cutoff"])
        self.assertEqual(b["aggregate"]["contributing"], ["1"])
        self.assertEqual(b["cutoff_basis"], "explicit")
        self.assertEqual(b["latest_published_available_at"], "2026-12-09T00:00:00+01:00")

    def test_week_boundary_monday_excluded_day_before_included(self):
        root = self.repo([make_match("1", date="2026-12-06"), make_match("2", date="2026-12-07")])
        b = generate(root)
        self.assertEqual(list(b["match_insights"]), ["1"])
        self.assertEqual(b["excluded"]["2"], ["match_date_not_before_bound"])
        self.assertEqual(b["aggregate"]["contributing"], ["1"])

    def test_late_evidence_and_per_match_availability(self):
        old_backlog = make_match("1", date="2026-10-03", available="2026-12-09T09:00:00+01:00")
        late = make_match("2", date="2026-12-01", available="2026-12-10T23:30:00+01:00")
        root = self.repo([old_backlog, late, make_match("3")])
        b = generate(root, cutoff="2026-12-10T12:00:00+01:00")
        self.assertEqual(sorted(b["match_insights"]), ["1", "3"])  # older backlog match is usable once available
        self.assertEqual(b["excluded"]["2"], ["available_at_after_cutoff"])
        earlier = generate(root, cutoff="2026-12-08T12:00:00+01:00")
        self.assertEqual(list(earlier["match_insights"]), ["3"])
        self.assertEqual(earlier["excluded"]["1"], ["available_at_after_cutoff"])

    def test_restricted_match_is_score_flow_only(self):
        root = self.repo([make_match("1"), make_match("2", eligible=False)])
        b = generate(root)
        self.assertEqual(sorted(b["match_insights"]), ["1", "2"])
        self.assertTrue(b["match_insights"]["1"]["rate_eligible"])
        self.assertFalse(b["match_insights"]["2"]["rate_eligible"])
        self.assertNotIn("by_score_phase", b["match_insights"]["2"]["insights"])
        self.assertEqual(b["aggregate"]["contributing"], ["1"])

    def test_scorecard_fallback_is_bound_into_bundle(self):
        import hashlib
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
        row = b["match_insights"]["1"]["insights"]["sets"][0]
        self.assertEqual(row["scorecard"]["scorecard_final"], [4, 0])
        self.assertIn({"path": "data/overlay/game-17.json", "sha256": m["inputs"]["overlay_sha256"]}, b["inputs"])
        self.assertEqual(b["aggregate"]["contributing"], [])
        path.write_bytes(raw + b" ")
        self.assertEqual(run("--root", str(root), "--check", str(root / f"data/authoring/{SEASON}/{WEEK}.json"))[0], 1)
        self.assertNotIn("scorecard", generate(root)["match_insights"]["1"]["insights"]["sets"][0])

    def test_unverified_excluded(self):
        root = self.repo([make_match("1"), make_match("2"), make_match("3"), make_match("4")],
                         states={"2": "pending_review", "3": "invalid"})
        b = generate(root)
        self.assertEqual(list(b["match_insights"]), ["1", "4"])
        for mid in ("2", "3"):
            self.assertEqual(b["excluded"][mid], ["reconciliation_not_verified"])

    def test_malformed_inputs_excluded_never_crash(self):
        root = self.repo([make_match("1"), make_match("2"), make_match("3", eligible=False), make_match("4")])
        video = root / "data/analytics/video/matches"
        (video / "2.json").write_text("{not json")
        (video / "5.json").write_text("[]")
        bad = make_match("3", eligible=False)
        del bad["sets"][0]["score_timeline"]
        (video / "3.json").write_text(json.dumps(bad))
        eligible_bad = make_match("4")
        eligible_bad["logged_rallies"] = "ten"
        (video / "4.json").write_text(json.dumps(eligible_bad))
        b = generate(root)
        self.assertEqual(list(b["match_insights"]), ["1"])
        for mid in ("2", "3", "4", "5"):
            self.assertEqual(b["excluded"][mid][-1], "match_file_malformed")

    def test_other_season_matches_ignored(self):
        root = self.repo([make_match("1"), make_match("2", season="2025-26")])
        b = generate(root)
        self.assertEqual(list(b["match_insights"]), ["1"])
        self.assertNotIn("2", b["excluded"])

    def test_no_eligible_matches(self):
        root = self.repo([make_match("1", date="2026-12-09")])
        b = generate(root)
        self.assertEqual(b["match_insights"], {})
        self.assertEqual(b["aggregate"]["contributing"], [])
        self.assertEqual(b["aggregate"]["seasons"][SEASON]["sideout"], ratio(0, 0))
        rc, _, _ = run("--root", str(root), "--check", str(root / f"data/authoring/{SEASON}/{WEEK}.json"))
        self.assertEqual(rc, 0)

    def test_reconciliation_warning_keeps_other_matches(self):
        root = self.repo([make_match("1"), make_match("2")],
                         states={"2": "pending_review"},
                         recording_blocking=["recording_reconciliation_attention", "stale_fetch"])
        b = generate(root)
        self.assertEqual(b["recording"], {"status": "ok", "blocking": ["recording_reconciliation_attention"]})
        self.assertEqual(b["aggregate"]["contributing"], ["1"])
        self.assertEqual(list(b["match_insights"]), ["1"])
        self.assertEqual(b["excluded"]["2"], ["reconciliation_not_verified"])

    def test_artifact_codes_block_recording(self):
        root = self.repo([make_match("1")], recording_blocking=["artifact_stale:data/analytics/video/matches/1.json"])
        self.assertEqual(generate(root)["recording"]["status"], "blocked")
        root2 = self.repo([make_match("1")], recording_blocking=["artifact_missing:data/normalized.json"])
        self.assertEqual(generate(root2)["recording"]["status"], "ok")

    def test_deterministic_and_check_passes(self):
        root = self.repo([make_match("1"), make_match("2", eligible=False)])
        target = root / f"data/authoring/{SEASON}/{WEEK}.json"
        generate(root)
        first = target.read_bytes()
        generate(root)
        self.assertEqual(first, target.read_bytes())
        self.assertEqual(run("--root", str(root), "--check", str(target))[0], 0)
        self.assertTrue(first.endswith(b"}\n"))
        self.assertEqual(json.loads(first)["tools"][0]["path"], "scripts/authoring_bundle.py")

    def test_changed_source_makes_check_fail(self):
        root = self.repo([make_match("1")])
        target = root / f"data/authoring/{SEASON}/{WEEK}.json"
        generate(root)
        changed = make_match("1", won=4)
        (root / "data/analytics/video/matches/1.json").write_text(json.dumps(changed))
        rc, _, err = run("--root", str(root), "--check", str(target))
        self.assertEqual(rc, 1)
        self.assertIn("input changed: data/analytics/video/matches/1.json", err)

    def test_direct_push_of_recording_sources_makes_bundle_check_fail(self):
        root = self.repo([make_match("1")])
        target = root / f"data/authoring/{SEASON}/{WEEK}.json"
        generate(root)
        self.assertEqual(run("--root", str(root), "--check", str(target))[0], 0)
        # a direct push changes the source export; outputs and readiness.json are untouched
        folder = root / f"recordings/matches/{SEASON}/1"
        folder.mkdir(parents=True)
        (folder / "rallies.csv").write_text("changed after publication")
        match_file = root / "data/analytics/video/matches/1.json"
        match = json.loads(match_file.read_text())
        match["season"], match["source_sha256"] = SEASON, {"rallies.csv": "0" * 64}
        match_file.write_text(json.dumps(match))
        rc, _, err = run("--root", str(root), "--check", str(target))
        self.assertEqual(rc, 1)
        self.assertIn("field differs: recording", err)
        regenerated = generate(root)
        self.assertEqual(regenerated["recording"]["status"], "blocked")
        self.assertNotIn("aggregate", regenerated)

    def test_changed_tool_makes_check_fail(self):
        root = self.repo([make_match("1")])
        target = root / f"data/authoring/{SEASON}/{WEEK}.json"
        bundle = generate(root)
        bundle["tools"][0]["sha256"] = "0" * 64
        target.write_text(authoring_bundle.render(bundle))
        rc, _, err = run("--root", str(root), "--check", str(target))
        self.assertEqual(rc, 1)
        self.assertIn("tool changed: scripts/authoring_bundle.py", err)

    def test_check_usage_errors(self):
        root = self.repo([make_match("1")])
        self.assertEqual(run("--root", str(root), "--check", str(root / "missing.json"))[0], 2)
        junk = root / "junk.json"
        junk.write_text("{")
        self.assertEqual(run("--root", str(root), "--check", str(junk))[0], 2)
        junk.write_text("{}")
        self.assertEqual(run("--root", str(root), "--check", str(junk))[0], 2)

    def test_explicit_cutoff_without_offset_rejected(self):
        root = self.repo([make_match("1")])
        rc, _, err = run("--root", str(root), "--season", SEASON, "--report-week", WEEK,
                         "--match-date-before", BOUND, "--cutoff", "2026-12-10T22:50:21")
        self.assertEqual(rc, 2)
        self.assertIn("UTC offset", err)
        self.assertFalse((root / "data/authoring").exists())

    def test_bound_must_be_monday_matching_week(self):
        root = self.repo([make_match("1")])
        for bound, week in (("2026-12-08", WEEK), ("2026-12-14", WEEK), ("nonsense", WEEK)):
            rc, _, _ = run("--root", str(root), "--season", SEASON, "--report-week", week,
                           "--match-date-before", bound, "--cutoff", CUTOFF)
            self.assertEqual(rc, 2, bound)

    def test_explicit_mode_requires_all_parameters(self):
        root = self.repo([make_match("1")])
        self.assertEqual(run("--root", str(root), "--season", SEASON)[0], 2)

    def test_from_readiness_pipeline_mode(self):
        root = self.repo([make_match("1")])
        rc, out, _ = run("--root", str(root), "--from-readiness")
        self.assertEqual(rc, 0, out)
        b = json.loads((root / f"data/authoring/{SEASON}/{WEEK}.json").read_text())
        self.assertEqual(b["cutoff_basis"], "publication_snapshot")
        self.assertEqual(b["knowledge_cutoff"], CUTOFF)
        self.assertEqual(b["match_date_before"], BOUND)
        self.assertEqual(b["fetched_at"], "2026-12-10T21:50:21+00:00")
        self.assertEqual(b["readiness"]["checked_at"], CUTOFF)
        self.assertEqual(run("--root", str(root), "--check-latest")[0], 0)
        paths = [i["path"] for i in b["inputs"]]
        self.assertEqual(paths, sorted(paths))
        for expected in ("data/readiness.json", "data/analytics/current.json", f"data/analytics/history/{SEASON}/{WEEK}.json",
                         "data/analytics/video/current.json", "data/analytics/video/reconciliation.json",
                         "data/analytics/video/matches/1.json"):
            self.assertIn(expected, paths)

    def test_malformed_eligibility_flag_never_enables_rates(self):
        bad = make_match("2")
        bad["analytical_eligibility"]["season_rate_aggregation"] = "false"
        root = self.repo([make_match("1"), bad])
        b = generate(root)
        self.assertEqual(b["aggregate"]["contributing"], ["1"])
        self.assertFalse(b["match_insights"]["2"]["rate_eligible"])
        self.assertFalse(b["match_insights"]["2"]["analytical_eligibility"]["season_rate_aggregation"])
        self.assertNotIn("by_score_phase", b["match_insights"]["2"]["insights"])

    def test_output_path_guard(self):
        root = self.repo([make_match("1")])
        for rel in ("data/readiness.json", "data/analytics/video/matches/1.json", "data/analytics/video/reconciliation.json",
                    "data/analytics/current.json", "data/other.json", "scripts/x.json", "recordings/x.json",
                    "reports/x.json", "match-reviews/x.json", ".github/x.json", "scripts/../data/readiness.json",
                    "DATA/readiness.json", "Data/Analytics/current.json", "data/AUTHORING_x.json", "x.json", "data/authoring"):
            before = (root / "data/readiness.json").read_bytes()
            rc, _, err = run("--root", str(root), "--from-readiness", "--out", str(root / rel))
            self.assertEqual(rc, 2, rel)
            self.assertEqual((root / "data/readiness.json").read_bytes(), before)
        self.assertEqual(run("--root", str(root), "--from-readiness", "--out", str(root / "data/authoring/x/y.json"))[0], 0)
        if os.path.exists(root / "Data") and os.path.samefile(root / "Data", root / "data"):  # case-insensitive filesystem only
            self.assertEqual(run("--root", str(root), "--from-readiness", "--out", str(root / "Data/Authoring/z.json"))[0], 0)
        alias = Path(str(root).upper())
        if alias.exists() and os.path.samefile(alias, root):  # case-insensitive filesystem: same directory, other spelling
            for rel in ("data/readiness.json", "DATA/readiness.json", "scripts/x.json"):
                before = (root / "data/readiness.json").read_bytes()
                self.assertEqual(run("--root", str(root), "--from-readiness", "--out", str(alias / rel))[0], 2, rel)
                self.assertEqual((root / "data/readiness.json").read_bytes(), before)
            self.assertEqual(run("--root", str(root), "--from-readiness", "--out", str(alias / "data/authoring/w.json"))[0], 0)

    def test_symlinked_authoring_dir_is_refused(self):
        root = self.repo([make_match("1")])
        (root / "data/authoring").symlink_to(root / "scripts") if (root / "scripts").exists() else (root / "data/authoring").symlink_to(root / "data/analytics")
        self.assertEqual(run("--root", str(root), "--from-readiness")[0], 2)

    def test_only_boolean_flags_are_normalised(self):
        m = make_match("1")
        m["analytical_eligibility"]["reason"] = "kept text"
        root = self.repo([m])
        elig = generate(root)["match_insights"]["1"]["analytical_eligibility"]
        self.assertEqual(elig["reason"], "kept text")

    def test_readme_in_authoring_dir_is_ignored(self):
        root = self.repo([make_match("1")])
        (root / "data/authoring").mkdir()
        (root / "data/authoring/README.md").write_text("pointer\n")
        self.assertEqual(run("--root", str(root), "--from-readiness")[0], 0)
        self.assertEqual(run("--root", str(root), "--check-latest")[0], 0)
        self.assertEqual((root / "data/authoring/README.md").read_text(), "pointer\n")

    def test_check_latest_rejects_bundle_with_other_parameters(self):
        root = self.repo([make_match("1")])
        generate(root, cutoff="2026-12-10T00:00:00+01:00")  # explicit bundle at the canonical path
        rc, _, err = run("--root", str(root), "--check-latest")
        self.assertEqual(rc, 1)
        self.assertIn("differs from readiness", err)
        self.assertEqual(run("--root", str(root), "--from-readiness")[0], 0)
        self.assertEqual(run("--root", str(root), "--check-latest")[0], 0)

    def test_from_readiness_without_snapshot_is_skipped(self):
        root = self.repo([make_match("1")], snapshot=False)
        for flag in ("--from-readiness", "--check-latest"):
            rc, out, _ = run("--root", str(root), flag)
            self.assertEqual(rc, 0)
            self.assertIn("SKIPPED", out)
        self.assertFalse((root / "data/authoring").exists())

    def test_from_readiness_malformed_readiness_fails_loudly(self):
        root = self.repo([make_match("1")])
        (root / "data/readiness.json").write_text("{")
        self.assertEqual(run("--root", str(root), "--from-readiness")[0], 2)
        (root / "data/readiness.json").unlink()
        self.assertEqual(run("--root", str(root), "--from-readiness")[0], 2)

    def test_from_readiness_requires_offset_checked_at(self):
        root = self.repo([make_match("1")], checked_at="2026-12-10T22:50:21")
        self.assertEqual(run("--root", str(root), "--from-readiness")[0], 2)

    def test_refuses_symlinked_output(self):
        root = self.repo([make_match("1")])
        (root / "data/authoring").mkdir()
        (root / "data/authoring" / SEASON).symlink_to(root / "elsewhere", target_is_directory=True)
        (root / "elsewhere").mkdir()
        rc, _, err = run("--root", str(root), "--from-readiness")
        self.assertEqual(rc, 2)
        self.assertFalse(list((root / "elsewhere").iterdir()))

    def test_no_own_commit_hash_and_no_temp_files(self):
        root = self.repo([make_match("1")])
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                        "commit", "-q", "--allow-empty", "-m", "x"], cwd=root, check=True)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
        text = (generate(root) and (root / f"data/authoring/{SEASON}/{WEEK}.json").read_text())
        self.assertNotIn(head, text)
        b = json.loads(text)
        for key in ("dirty", "snapshot", "source_revision"):
            self.assertNotIn(key, b["aggregate"])
        self.assertEqual(b["readiness"]["source_revision"], HEAD_SHA)  # copied from readiness, never HEAD
        self.assertEqual([p.name for p in (root / f"data/authoring/{SEASON}").iterdir()], [f"{WEEK}.json"])


class RealRepositoryTests(unittest.TestCase):
    def test_w50_w51_boundary_values_on_real_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bundle.json"
            rc, _, err = run("--root", str(REPO), "--season", SEASON, "--report-week", "2026-W51",
                             "--match-date-before", "2026-12-14", "--cutoff", "2026-12-11T12:00:00+01:00", "--out", str(out))
            self.assertEqual(rc, 0, err)
            b = json.loads(out.read_text())
        if "aggregate" not in b:
            self.skipTest("recording evidence is blocked in the current tree")
        season = b["aggregate"]["seasons"][SEASON]
        if b["aggregate"]["contributing"] != ["2017479", "2017651"]:
            # Pinned to the 11 Dec 2026 evidence; a later quarantine or correction changes the baseline legitimately.
            self.skipTest("published recording evidence changed since the pinned baseline")
        self.assertEqual((season["sideout"]["won"], season["sideout"]["attempts"]), (86, 167))
        self.assertEqual((season["breakpoint"]["won"], season["breakpoint"]["attempts"]), (65, 150))
        self.assertEqual(b["aggregate"]["contributing"], sorted(b["aggregate"]["contributing"]))
        self.assertTrue(set(b["aggregate"]["contributing"]) <= set(b["match_insights"]))


if __name__ == "__main__":
    unittest.main()
