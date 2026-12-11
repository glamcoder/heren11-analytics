import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from analyze_recordings import RATE_KEYS
from recording_aggregate import aggregate, compare_current, main, parse_cutoff

REAL = Path(__file__).resolve().parent.parent / "data" / "analytics" / "video"


def r(won, attempts):
    return {"won": won, "attempts": attempts, "rate": round(won / attempts, 4) if attempts else None}


def make_match(mid, date="2026-11-01", available="2026-11-02T10:00:00+01:00", eligible=True, won=3, attempts=5, season="2026-27"):
    st = {k: r(won, attempts) for k in RATE_KEYS}
    st.update(outcomes={"us:kill": 1}, outcome_confidence={"unknown": 1}, rally_phases={"us:serve": 1},
              phase_confidence={"unknown": 1}, review_scope={"reviewed": 1}, score_update_timestamps=2, score_timeline=[])
    m = {"match_id": mid, "season": season, "match_date": date, "analytical_eligibility": {"season_rate_aggregation": eligible},
         "logged_rallies": 10, "expected_rallies": 12, "sets": [st]}
    if available is not None:
        m["available_at"] = available
    return m


def build(tmp, matches, states=None, quarantined=()):
    d = Path(tmp)
    (d / "matches").mkdir()
    for m in matches:
        (d / "matches" / f"{m['match_id']}.json").write_text(json.dumps(m))
    states = states or {}
    recon = {"status": "ok", "matches": [{"match_id": m["match_id"], "state": states.get(m["match_id"], "verified")} for m in matches]}
    (d / "reconciliation.json").write_text(json.dumps(recon))
    (d / "current.json").write_text(json.dumps({"quarantined_match_ids": list(quarantined), "season_metrics": {}}))
    return d


CUT = parse_cutoff("2026-12-01T00:00:00+01:00")


class AggregateTests(unittest.TestCase):
    def run_agg(self, matches, cutoff=CUT, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            return aggregate(build(tmp, matches, **kw), cutoff)

    def reasons(self, out, mid):
        return next(e["reasons"] for e in out["excluded"] if e["match_id"] == mid)

    def test_numerators_and_denominators_sum(self):
        out = self.run_agg([make_match("1", won=3, attempts=5), make_match("2", won=1, attempts=4)])
        self.assertEqual(out["contributing"], ["1", "2"])
        self.assertEqual(out["seasons"]["2026-27"]["sideout"], r(4, 9))
        self.assertEqual(out["seasons"]["2026-27"]["contributing_coverage"], r(20, 24))
        self.assertEqual(out["excluded"], [])

    def test_cutoff_before_match_date_excludes(self):
        out = self.run_agg([make_match("1", date="2026-12-05")])
        self.assertEqual(self.reasons(out, "1"), ["match_date_after_cutoff"])
        self.assertEqual(out["contributing"], [])

    def test_available_after_cutoff_excludes_historical(self):
        out = self.run_agg([make_match("1", date="2026-11-01", available="2026-12-02T00:00:00+01:00")])
        self.assertEqual(self.reasons(out, "1"), ["available_at_after_cutoff"])

    def test_restricted_eligibility_excluded(self):
        out = self.run_agg([make_match("1", eligible=False)])
        self.assertEqual(self.reasons(out, "1"), ["not_eligible_for_season_rate_aggregation"])

    def test_disputed_reconciliation_excluded(self):
        out = self.run_agg([make_match("1"), make_match("2")], states={"1": "pending_review", "2": "invalid"})
        self.assertEqual(self.reasons(out, "1"), ["reconciliation_pending_review"])
        self.assertEqual(self.reasons(out, "2"), ["reconciliation_invalid"])

    def test_quarantined_excluded(self):
        out = self.run_agg([make_match("1")], quarantined=["1"])
        self.assertEqual(self.reasons(out, "1"), ["quarantined"])

    def test_missing_available_at_excluded(self):
        out = self.run_agg([make_match("1", available=None), make_match("2", available="not a time")])
        self.assertEqual(self.reasons(out, "1"), ["available_at_missing_or_invalid"])
        self.assertEqual(self.reasons(out, "2"), ["available_at_missing_or_invalid"])

    def test_empty_result_has_null_rates(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = aggregate(build(tmp, [make_match("1", eligible=False)]), CUT, season="2026-27")
        self.assertEqual(out["seasons"]["2026-27"]["sideout"], {"won": 0, "attempts": 0, "rate": None})
        self.assertEqual(out["contributing"], [])

    def test_held_match_absent_from_matches_dir_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, [make_match("1"), make_match("2")], states={"2": "pending_review"}, quarantined=["2"])
            (d / "matches" / "2.json").unlink()
            out = aggregate(d, CUT)
        self.assertEqual(out["contributing"], ["1"])
        self.assertEqual(self.reasons(out, "2"), ["reconciliation_pending_review", "quarantined", "no_published_match_file"])

    def test_restricted_only_season_gets_zero_summary_and_matches_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, [make_match("1", eligible=False)])
            out = aggregate(d, CUT)
            self.assertEqual(out["seasons"]["2026-27"]["sideout"], r(0, 0))
            self.assertEqual(out["seasons"]["2026-27"]["contributing_match_ids"], [])
            current = {"season_metrics": {"2026-27": {k: v for k, v in out["seasons"]["2026-27"].items() if k != "by_score_phase"}}}
            (d / "current.json").write_text(json.dumps(current))
            self.assertEqual(compare_current(out, d), [])

    def test_check_current_with_season_compares_only_that_season(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, [make_match("1"), make_match("2", season="2025-26")])
            full = aggregate(d, CUT)
            strip = lambda v: {k: x for k, x in v.items() if k != "by_score_phase"}
            (d / "current.json").write_text(json.dumps({"season_metrics": {s: strip(v) for s, v in full["seasons"].items()}}))
            one = aggregate(d, CUT, season="2026-27")
            self.assertEqual(list(one["seasons"]), ["2026-27"])
            self.assertEqual(compare_current(one, d), [])

    def test_snapshot_marker_and_pinned_revision(self):
        env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "commit.gpgsign", "GIT_CONFIG_VALUE_0": "false",
               "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@example.com", "PATH": __import__("os").environ["PATH"], "HOME": tempfile.gettempdir()}
        with tempfile.TemporaryDirectory() as tmp:
            git = lambda *a: subprocess.run(["git", "-C", tmp, *a], env=env, capture_output=True, text=True, check=True).stdout.strip()
            git("init", "-q")
            (Path(tmp) / "video").mkdir()
            d = build(Path(tmp) / "video", [make_match("1", won=3, attempts=5)])
            git("add", "-A"); git("commit", "-q", "-m", "one")
            rev = git("rev-parse", "HEAD")
            (d / "matches" / "1.json").write_text(json.dumps(make_match("1", won=1, attempts=5)))
            wt = aggregate(d, CUT)
            self.assertEqual((wt["snapshot"], wt["dirty"], wt["source_revision"]), ("working_tree", True, rev))
            self.assertEqual(wt["seasons"]["2026-27"]["sideout"], r(1, 5))
            pinned = aggregate(d, CUT, revision=rev)
            self.assertEqual(pinned["snapshot"], "git_revision")
            self.assertEqual(pinned["source_revision"], rev)
            self.assertNotIn("dirty", pinned)
            self.assertEqual(pinned["seasons"]["2026-27"]["sideout"], r(3, 5))

    def test_naive_cutoff_rejected(self):
        with self.assertRaises(Exception):
            parse_cutoff("2026-12-01T00:00:00")

    def test_inputs_hashed_and_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, [make_match("1")])
            a, b = aggregate(d, CUT), aggregate(d, CUT)
        self.assertEqual(a, b)
        self.assertTrue(all(len(i["sha256"]) == 64 for i in a["inputs"]))
        self.assertIn("reconciliation.json", [i["path"] for i in a["inputs"]])


class RealDataTests(unittest.TestCase):
    def test_matches_published_current(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = main(["--cutoff", "2999-01-01T00:00:00+00:00", "--check-current", "--dir", str(REAL)])
        self.assertEqual(rc, 0)
        published = json.loads((REAL / "current.json").read_text())["season_metrics"]
        got = json.loads(out.getvalue())["seasons"]
        for season, pub in published.items():
            for k in RATE_KEYS:
                self.assertEqual(got[season][k], pub[k])

    def test_early_cutoff_mismatch_fails_check(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = main(["--cutoff", "2000-01-01T00:00:00+00:00", "--check-current", "--dir", str(REAL)])
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
