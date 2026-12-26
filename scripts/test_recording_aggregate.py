import contextlib
import datetime
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from analyze_recordings import RATE_KEYS
from recording_aggregate import aggregate, compare_current, main, parse_cutoff

REAL = Path(__file__).resolve().parent.parent / "data" / "analytics" / "video"
MISSING = object()
dt_date = datetime.date.fromisoformat
CUT = parse_cutoff("2026-12-01T00:00:00+01:00")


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


def build(tmp, matches, states=None):
    d = Path(tmp)
    (d / "matches").mkdir(exist_ok=True)
    for m in matches:
        (d / "matches" / f"{m['match_id']}.json").write_text(json.dumps(m))
    states = states or {}
    recon = {"status": "ok", "matches": [{"match_id": m["match_id"], "state": states.get(m["match_id"], "verified")} for m in matches]}
    (d / "reconciliation.json").write_text(json.dumps(recon))
    (d / "current.json").write_text(json.dumps({"season_metrics": {}}))
    return d


class AggregateTests(unittest.TestCase):
    def run_agg(self, matches, cutoff=CUT, match_date_before=None, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            return aggregate(build(tmp, matches, **kw), cutoff, match_date_before=match_date_before)

    def reasons(self, out, mid):
        return next(e["reasons"] for e in out["excluded"] if e["match_id"] == mid)

    def test_pooling_cutoffs_and_exclusions(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, [make_match("1", won=3, attempts=5), make_match("2", won=1, attempts=4)])
            a, b = aggregate(d, CUT), aggregate(d, CUT)
        self.assertEqual(a, b)
        self.assertEqual((a["contributing"], a["seasons"]["2026-27"]["sideout"]), (["1", "2"], r(4, 9)))
        self.assertEqual(a["seasons"]["2026-27"]["contributing_coverage"], r(20, 24))
        self.assertIn("reconciliation.json", [i["path"] for i in a["inputs"]])

        matches = [
            make_match("ok"), make_match("after_date", date="2026-12-05"),
            make_match("after_avail", available="2026-12-02T00:00:00+01:00"),
            make_match("restricted", eligible=False), make_match("pending"), make_match("invalid"),
            make_match("no_avail", available=None), make_match("bad_avail", available="not a time"),
            make_match("missing_file"), make_match("held_missing"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, matches, states={"pending": "pending_review", "invalid": "invalid", "held_missing": "pending_review"})
            (d / "matches" / "missing_file.json").unlink()
            (d / "matches" / "held_missing.json").unlink()
            out = aggregate(d, CUT)
        self.assertEqual(out["contributing"], ["ok"])
        for mid, want in {
            "after_date": ["match_date_after_cutoff"], "after_avail": ["available_at_after_cutoff"],
            "restricted": ["not_eligible_for_season_rate_aggregation"],
            "pending": ["reconciliation_pending_review"], "invalid": ["reconciliation_invalid"],
            "no_avail": ["available_at_missing_or_invalid"], "bad_avail": ["available_at_missing_or_invalid"],
            "missing_file": ["published_match_file_missing"],
            "held_missing": ["reconciliation_pending_review", "no_published_match_file"],
        }.items():
            self.assertEqual(self.reasons(out, mid), want, mid)

        late = parse_cutoff("2026-12-09T12:00:00+01:00")
        ms = [make_match("1", date="2026-12-06", available="2026-12-08T09:00:00+01:00"),
              make_match("2", date="2026-12-07", available="2026-12-08T09:00:00+01:00")]
        self.assertEqual(self.run_agg(ms, cutoff=late, match_date_before=dt_date("2026-12-07"))["contributing"], ["1"])
        self.assertEqual(self.run_agg(ms, cutoff=late)["contributing"], ["1", "2"])
        with self.assertRaises(Exception):
            parse_cutoff("2026-12-01T00:00:00")

        strip = lambda v: {k: x for k, x in v.items() if k != "by_score_phase"}
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, [make_match("1"), make_match("2", season="2025-26"), make_match("3", eligible=False)])
            full = aggregate(d, CUT)
            (d / "current.json").write_text(json.dumps({"season_metrics": {s: strip(v) for s, v in full["seasons"].items()}}))
            one = aggregate(d, CUT, season="2026-27")
            self.assertEqual(compare_current(one, d), [])
            wrong = dict(strip(one["seasons"]["2026-27"]), excluded_match_ids=[])
            self.assertTrue(compare_current(one, d, current={"season_metrics": {"2026-27": wrong}}))

    def test_pinned_git_revision_and_malformed_fail_closed(self):
        env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "commit.gpgsign", "GIT_CONFIG_VALUE_0": "false",
               "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@example.com", "PATH": os.environ["PATH"], "HOME": tempfile.gettempdir()}
        with tempfile.TemporaryDirectory() as tmp:
            git = lambda *a: subprocess.run(["git", "-C", tmp, *a], env=env, capture_output=True, text=True, check=True).stdout.strip()
            git("init", "-q")
            (Path(tmp) / "video").mkdir()
            d = build(Path(tmp) / "video", [make_match("1", won=3, attempts=5)])
            git("add", "-A"); git("commit", "-q", "-m", "v1")
            rev_v1 = git("rev-parse", "HEAD")
            (d / "reconciliation.json").unlink()
            git("add", "-A"); git("commit", "-q", "-m", "no-recon")
            rev_norecon = git("rev-parse", "HEAD")
            (d / "reconciliation.json").write_text(json.dumps({"status": "ok", "matches": [{"match_id": "1", "state": "disputed"}]}))
            git("add", "-A"); git("commit", "-q", "-m", "disputed")
            rev_disputed = git("rev-parse", "HEAD")
            (d / "matches" / "1.json").write_text(json.dumps(make_match("1", won=1, attempts=5)))
            (d / "reconciliation.json").write_text(json.dumps({"status": "ok", "matches": [{"match_id": "1", "state": "verified"}]}))
            self.assertEqual((aggregate(d, CUT)["dirty"], aggregate(d, CUT, revision=rev_v1)["seasons"]["2026-27"]["sideout"]), (True, r(3, 5)))
            self.assertEqual(self.reasons(aggregate(d, CUT, revision=rev_norecon), "1"), ["reconciliation_index_absent_at_revision"])
            self.assertEqual(self.reasons(aggregate(d, CUT, revision=rev_disputed), "1"), ["reconciliation_disputed"])

        ms = [make_match("ok")]
        for i, v in enumerate((1e309, float("nan"), True, -1, 2.5, "3")):
            m = make_match(f"c{i}"); m["sets"][0]["sideout"]["won"] = v; ms.append(m)
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, ms)
            (d / "matches" / "raw_bad.json").write_text("{not json")
            (d / "matches" / "c0.json").write_text(json.dumps(ms[1]).replace("Infinity", "1e309"))
            recon = json.loads((d / "reconciliation.json").read_text())
            recon["matches"] += [{"match_id": [], "state": "verified"}, "x", None]
            (d / "reconciliation.json").write_text(json.dumps(recon))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                main(["--cutoff", "2026-12-01T00:00:00+01:00", "--dir", str(d)])
            out = json.loads(buf.getvalue(), parse_constant=lambda c: self.fail(f"non-strict JSON {c}"))
        self.assertEqual(out["contributing"], ["ok"])
        for mid in [*(f"c{i}" for i in range(6)), "raw_bad"]:
            self.assertEqual(self.reasons(out, mid), ["match_file_malformed"])

    def test_out_path_and_symlink_safety(self):
        zero = ["--cutoff", "2999-01-01T00:00:00+00:00"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".git").mkdir()
            (root / "video").mkdir()
            d = build(root / "video", [make_match("1")])
            before = (d / "matches" / "1.json").read_bytes()
            link = root / "link.json"; link.symlink_to(d / "matches" / "1.json")
            realdir = root / "real"; realdir.mkdir()
            (root / "linkdir").symlink_to(realdir)
            dangling = root / "dangling.json"; dangling.symlink_to(root / "nowhere.json")
            ext = root / "ext.json"; ext.write_text("{}")
            (d / "matches" / "ext.json").symlink_to(ext)
            for target in (d / "current.json", d / "new.json", link, root / "linkdir" / "o.json", dangling, ext):
                with self.subTest(target=target), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
                    main([*zero, "--dir", str(d), "--out", str(target)])
                self.assertEqual(cm.exception.code, 2)
            self.assertEqual((d / "matches" / "1.json").read_bytes(), before)
            self.assertFalse((root / "nowhere.json").exists())
            ok = root / "ok.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main([*zero, "--dir", str(d), "--out", str(ok)]), 0)
            self.assertTrue(ok.exists())


class RealDataTests(unittest.TestCase):
    def test_real_data_matches_published_current(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = main(["--cutoff", "2999-01-01T00:00:00+00:00", "--check-current", "--dir", str(REAL)])
        self.assertEqual(rc, 0)
        published = json.loads((REAL / "current.json").read_text())["season_metrics"]
        got = json.loads(out.getvalue())["seasons"]
        for season, pub in published.items():
            for k in RATE_KEYS:
                self.assertEqual(got[season][k], pub[k])
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--cutoff", "2000-01-01T00:00:00+00:00", "--check-current", "--dir", str(REAL)]), 1)


if __name__ == "__main__":
    unittest.main()
