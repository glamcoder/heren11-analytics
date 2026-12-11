import contextlib
import datetime
import io
import json
import subprocess
import sys
import tempfile
from unittest import mock
import unittest
from pathlib import Path

from analyze_recordings import RATE_KEYS
import recording_aggregate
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


MISSING = object()
dt_date = datetime.date.fromisoformat
CUT = parse_cutoff("2026-12-01T00:00:00+01:00")


class AggregateTests(unittest.TestCase):
    def run_agg(self, matches, cutoff=CUT, match_date_before=None, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            return aggregate(build(tmp, matches, **kw), cutoff, match_date_before=match_date_before)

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

    def test_verified_id_without_file_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, [make_match("1"), make_match("2")])
            (d / "matches" / "2.json").unlink()
            out = aggregate(d, CUT)
        self.assertEqual(out["contributing"], ["1"])
        self.assertEqual(self.reasons(out, "2"), ["published_match_file_missing"])

    def test_revision_without_reconciliation_index_excludes_everything(self):
        env = dict(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="commit.gpgsign", GIT_CONFIG_VALUE_0="false",
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@example.com", PATH=__import__("os").environ["PATH"], HOME=tempfile.gettempdir())
        with tempfile.TemporaryDirectory() as tmp:
            git = lambda *a: subprocess.run(["git", "-C", tmp, *a], env=env, capture_output=True, text=True, check=True).stdout.strip()
            git("init", "-q")
            d = build(Path(tmp), [make_match("1")])
            (d / "reconciliation.json").unlink()
            (d / "current.json").unlink()
            git("add", "-A"); git("commit", "-q", "-m", "old")
            out = aggregate(d, CUT, revision=git("rev-parse", "HEAD"))
        self.assertEqual(out["contributing"], [])
        self.assertEqual(self.reasons(out, "1"), ["reconciliation_index_absent_at_revision"])
        self.assertEqual(out["reconciliation_index"], "absent_at_revision")

    def test_check_current_reuses_parsed_current_json(self):
        reads = []
        real = recording_aggregate.Snapshot.read

        def spy(self, name):
            reads.append(name)
            return real(self, name)
        with mock.patch.object(recording_aggregate.Snapshot, "read", spy), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = main(["--cutoff", "2999-01-01T00:00:00+00:00", "--check-current", "--dir", str(REAL)])
        self.assertEqual(rc, 0)
        self.assertEqual(reads.count("current.json"), 1)

    def test_out_refuses_paths_inside_analytics_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "video").mkdir()
            d = build(Path(tmp) / "video", [make_match("1")])
            for target in (d / "current.json", d / "new.json"):
                before = target.read_bytes() if target.exists() else None
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
                    main(["--cutoff", "2999-01-01T00:00:00+00:00", "--dir", str(d), "--out", str(target)])
                self.assertEqual(cm.exception.code, 2)
                self.assertEqual(target.read_bytes() if target.exists() else None, before)
            ok = Path(tmp) / "out.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--cutoff", "2999-01-01T00:00:00+00:00", "--dir", str(d), "--out", str(ok)]), 0)
            self.assertTrue(ok.exists())

    def test_compare_current_checks_excluded_match_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, [make_match("1"), make_match("2", eligible=False)])
            out = aggregate(d, CUT)
            season = {k: v for k, v in out["seasons"]["2026-27"].items() if k != "by_score_phase"}
            self.assertEqual(season["excluded_match_ids"], ["2"])
            self.assertEqual(compare_current(out, d, current={"season_metrics": {"2026-27": season}}), [])
            wrong = dict(season, excluded_match_ids=[])
            diffs = compare_current(out, d, current={"season_metrics": {"2026-27": wrong}})
            self.assertTrue(any("excluded_match_ids" in x for x in diffs))

    def test_compare_current_requires_exclusion_list_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, [make_match("1")])
            out = aggregate(d, CUT)
            season = {k: v for k, v in out["seasons"]["2026-27"].items() if k != "by_score_phase"}
            for key in ("excluded_match_ids", "contributing_match_ids"):
                bad = {k: v for k, v in season.items() if k != key}
                diffs = compare_current(out, d, current={"season_metrics": {"2026-27": bad}})
                self.assertTrue(any(key in x and "missing" in x for x in diffs), diffs)

    def test_revision_reconciliation_state_governs_not_working_tree(self):
        env = dict(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="commit.gpgsign", GIT_CONFIG_VALUE_0="false",
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@example.com", PATH=__import__("os").environ["PATH"], HOME=tempfile.gettempdir())
        with tempfile.TemporaryDirectory() as tmp:
            git = lambda *a: subprocess.run(["git", "-C", tmp, *a], env=env, capture_output=True, text=True, check=True).stdout.strip()
            git("init", "-q")
            d = build(Path(tmp), [make_match("1")], states={"1": "disputed"})
            git("add", "-A"); git("commit", "-q", "-m", "disputed")
            rev = git("rev-parse", "HEAD")
            (d / "reconciliation.json").write_text(json.dumps({"status": "ok", "matches": [{"match_id": "1", "state": "verified"}]}))
            self.assertEqual(aggregate(d, CUT)["contributing"], ["1"])
            out = aggregate(d, CUT, revision=rev)
        self.assertEqual(out["contributing"], [])
        self.assertEqual(self.reasons(out, "1"), ["reconciliation_disputed"])

    def test_out_refuses_symlinks_and_input_targets(self):
        zero = ["--cutoff", "2999-01-01T00:00:00+00:00"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".git").mkdir()
            (root / "video").mkdir()
            d = build(root / "video", [make_match("1")])
            before = (d / "matches" / "1.json").read_bytes()
            link = root / "link.json"
            link.symlink_to(d / "matches" / "1.json")
            realdir = root / "real"
            realdir.mkdir()
            (root / "linkdir").symlink_to(realdir)
            dangling = root / "dangling.json"
            dangling.symlink_to(root / "nowhere.json")
            for target in (link, root / "linkdir" / "o.json", dangling):
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
                    main([*zero, "--dir", str(d), "--out", str(target)])
                self.assertEqual(cm.exception.code, 2, target)
            self.assertEqual((d / "matches" / "1.json").read_bytes(), before)
            self.assertFalse((root / "nowhere.json").exists())
            self.assertEqual(list(realdir.iterdir()), [])
            # a hard link would be a distinct path; a symlinked input inside the dir that resolves to --out target is refused
            ext = root / "ext.json"
            ext.write_text("{}")
            (d / "matches" / "ext.json").symlink_to(ext)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main([*zero, "--dir", str(d), "--out", str(ext)])
            self.assertEqual(ext.read_text(), "{}")
            ok = root / "ok.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main([*zero, "--dir", str(d), "--out", str(ok)]), 0)
            self.assertTrue(ok.exists())
            self.assertEqual([p.name for p in root.iterdir() if p.name.endswith(".tmp")], [])

    def test_score_flow_cutoff_drops_held_and_quarantined(self):
        script = Path(__file__).resolve().parent / "score_flow_insights.py"
        with tempfile.TemporaryDirectory() as tmp:
            ms = [make_match(str(i)) for i in (1, 2, 3)]
            for m in ms:
                m.update(opponent="X", sets=[])
                m["sideout"] = m["breakpoint"] = r(1, 2)
            d = build(tmp, ms, states={"2": "invalid"}, quarantined=["3"])
            files = [str(d / "matches" / f"{i}.json") for i in (1, 2, 3)]
            run = lambda *extra: subprocess.run([sys.executable, str(script), *files, *extra], capture_output=True, text=True)
            res = run("--cutoff", "2999-01-01T00:00:00+00:00")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual([m["match_id"] for m in json.loads(res.stdout)] if res.stdout.lstrip().startswith("[") else [json.loads(res.stdout)["match_id"]], ["1"])
            (d / "reconciliation.json").unlink()
            self.assertEqual(run("--cutoff", "2999-01-01T00:00:00+00:00").returncode, 2)

    def test_score_flow_cutoff_rejects_file_from_another_snapshot(self):
        script = Path(__file__).resolve().parent / "score_flow_insights.py"
        with tempfile.TemporaryDirectory() as tmp:
            m = make_match("1")
            m.update(opponent="X", sets=[])
            m["sideout"] = m["breakpoint"] = r(1, 2)
            d = build(tmp, [m])
            stale = Path(tmp) / "stale.json"
            stale.write_text((d / "matches" / "1.json").read_text())
            m["official_score_correction"] = True  # the verified snapshot now holds a corrected revision
            (d / "matches" / "1.json").write_text(json.dumps(m))
            cmd = [sys.executable, str(script), str(stale), "--dir", str(d), "--cutoff", "2999-01-01T00:00:00+00:00"]
            res = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(res.returncode, 2)
            self.assertIn("not byte-identical", res.stderr)
            cmd[2] = str(d / "matches" / "1.json")
            self.assertEqual(subprocess.run(cmd, capture_output=True, text=True).returncode, 0)

    def test_malformed_match_file_is_excluded_not_fatal(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, [make_match("1"), make_match("2"), make_match("3")])
            (d / "matches" / "2.json").write_text("[]")
            (d / "matches" / "3.json").write_text("{not json")
            out = aggregate(d, CUT)
        self.assertEqual(out["contributing"], ["1"])
        self.assertEqual(self.reasons(out, "2"), ["match_file_malformed"])
        self.assertEqual(self.reasons(out, "3"), ["match_file_malformed"])

    def test_malformed_match_objects_are_excluded_not_fatal(self):
        def sets_(f):
            m = make_match("x"); f(m["sets"][0]); return {"sets": [m["sets"][0]]}
        bad = {
            "sets_null": {"sets": None}, "sets_str": {"sets": "x"}, "sets_missing": {"sets": MISSING},
            "set_not_dict": {"sets": [1]}, "set_null": {"sets": [None]},
            "rate_missing": sets_(lambda st: st.pop("sideout")), "rate_null": sets_(lambda st: st.update(sideout=None)),
            "rate_won_str": sets_(lambda st: st.update(sideout={"won": "a", "attempts": 1})),
            "counter_list": sets_(lambda st: st.update(outcomes=[1])),
            "counter_nested": sets_(lambda st: st.update(outcomes={"a": {"b": 1}})),
            "timestamps_null": sets_(lambda st: st.update(score_update_timestamps=None)),
            "timeline_null": sets_(lambda st: st.update(score_timeline=None)),
            "timeline_row_bad": sets_(lambda st: st.update(score_timeline=[{"before": [0], "after": [1, 0], "serving": "us"}])),
            "timeline_row_str": sets_(lambda st: st.update(score_timeline=["x"])),
            "season_null": {"season": None}, "season_list": {"season": ["a"]},
            "logged_null": {"logged_rallies": None}, "expected_str": {"expected_rallies": "12"},
        }
        ms = [make_match("ok")]
        for i, (name, patch) in enumerate(bad.items()):
            m = make_match(f"b{i}")
            for k, v in patch.items():
                if v is MISSING: m.pop(k)
                else: m[k] = v
            ms.append(m)
        out = self.run_agg(ms)
        self.assertEqual(out["contributing"], ["ok"])
        for i in range(len(bad)):
            self.assertEqual(self.reasons(out, f"b{i}"), ["match_file_malformed"], list(bad)[i])
        # Other malformed top-level shapes fail through explicit reasons, never an exception.
        for patch in ({"match_id": None}, {"match_date": 5}, {"available_at": 5}, {"analytical_eligibility": []}, {"analytical_eligibility": None}):
            m = make_match("z"); m.update(patch)
            out = self.run_agg([make_match("ok"), m])
            self.assertEqual(out["contributing"], ["ok"], patch)

    def test_non_integer_counts_are_malformed_and_output_is_strict_json(self):
        ms = [make_match("ok")]
        for i, v in enumerate((1e309, float("nan"), True, -1, 2.5, "3", 10**30 * 1.0)):
            m = make_match(f"c{i}"); m["sets"][0]["sideout"]["won"] = v; ms.append(m)
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, ms)
            (d / "matches" / "c0.json").write_text(json.dumps(ms[1]).replace("Infinity", "1e309"))
            out = aggregate(d, CUT)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                main(["--cutoff", "2026-12-01T00:00:00+01:00", "--dir", str(d)])
            json.loads(buf.getvalue(), parse_constant=lambda c: self.fail(f"non-strict JSON constant {c}"))
        self.assertEqual(out["contributing"], ["ok"])
        for i in range(7):
            self.assertEqual(self.reasons(out, f"c{i}"), ["match_file_malformed"], i)

    def test_malformed_quarantine_data_fails_closed(self):
        for bad in ([{}], [["1"]], [1], "1", None, {"1": True}, 7):
            with tempfile.TemporaryDirectory() as tmp:
                d = build(tmp, [make_match("1"), make_match("2")])
                (d / "current.json").write_text(json.dumps({"quarantined_match_ids": bad, "season_metrics": {}}))
                out = aggregate(d, CUT)
            self.assertEqual(out["contributing"], [], bad)
            self.assertEqual(self.reasons(out, "1"), ["quarantine_index_malformed"], bad)
        with tempfile.TemporaryDirectory() as tmp:  # a list of strings still works
            d = build(tmp, [make_match("1"), make_match("2")], quarantined=["2"])
            self.assertEqual(aggregate(d, CUT)["contributing"], ["1"])

    def test_malformed_reconciliation_rows_do_not_abort_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, [make_match("1"), make_match("2")])
            recon = json.loads((d / "reconciliation.json").read_text())
            recon["matches"] = [x for x in recon["matches"] if x["match_id"] == "1"]
            recon["matches"] += [{"match_id": [], "state": "verified"}, {"match_id": {}, "state": []}, "x", None]
            (d / "reconciliation.json").write_text(json.dumps(recon))
            out = aggregate(d, CUT)
        self.assertEqual(out["contributing"], ["1"])
        self.assertEqual(self.reasons(out, "2"), ["reconciliation_state_missing"])

    def test_score_flow_cutoff_survives_malformed_reconciliation_and_quarantine(self):
        script = Path(__file__).resolve().parent / "score_flow_insights.py"
        with tempfile.TemporaryDirectory() as tmp:
            m = make_match("1"); m.update(opponent="X", sets=[]); m["sideout"] = m["breakpoint"] = r(1, 2)
            d = build(tmp, [m])
            f = str(d / "matches" / "1.json")
            run = lambda: subprocess.run([sys.executable, str(script), f, "--cutoff", "2999-01-01T00:00:00+00:00"], capture_output=True, text=True)
            recon = json.loads((d / "reconciliation.json").read_text())
            recon["matches"].append({"match_id": [], "state": "verified"})
            (d / "reconciliation.json").write_text(json.dumps(recon))
            res = run()
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(json.loads(res.stdout)["match_id"], "1")
            (d / "current.json").write_text(json.dumps({"quarantined_match_ids": "1", "season_metrics": {}}))
            res = run()
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(json.loads(res.stdout) if res.stdout.strip() else [], [])

    def test_maximum_utc_cutoff_is_a_clean_error(self):
        with self.assertRaises(Exception) as cm:
            parse_cutoff("9999-12-31T23:59:59Z")
        self.assertIn("cutoff", str(cm.exception))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ex:
            main(["--cutoff", "9999-12-31T23:59:59Z"])
        self.assertEqual(ex.exception.code, 2)

    def test_match_date_before_is_exclusive_and_separate_from_knowledge_cutoff(self):
        late = parse_cutoff("2026-12-09T12:00:00+01:00")
        before = dt_date("2026-12-07")
        ms = [make_match("1", date="2026-12-06", available="2026-12-08T09:00:00+01:00"),   # Sunday, available Tuesday
              make_match("2", date="2026-12-07", available="2026-12-08T09:00:00+01:00"),   # Monday: not before the bound
              make_match("3", date="2026-11-30", available="2026-12-10T09:00:00+01:00")]   # before the week, learned too late
        out = self.run_agg(ms, cutoff=late, match_date_before=before)
        self.assertEqual(out["contributing"], ["1"])
        self.assertEqual(self.reasons(out, "2"), ["match_date_not_before_bound"])
        self.assertEqual(self.reasons(out, "3"), ["available_at_after_cutoff"])
        self.assertEqual(out["match_date_before"], "2026-12-07")
        self.assertEqual(out["cutoff"], late.isoformat())
        # Without the bound the Monday match passes: one cutoff alone cannot express the report week.
        self.assertEqual(self.run_agg(ms, cutoff=late)["contributing"], ["1", "2"])

    def test_cutoff_match_date_uses_amsterdam_date(self):
        # Monday 00:10 Amsterdam match date; cutoffs are the same instant in different offsets.
        m = make_match("1", date="2026-12-07", available="2026-12-07T00:10:00+01:00")
        a = self.run_agg([m], cutoff=parse_cutoff("2026-12-07T00:30:00+01:00"))
        b = self.run_agg([m], cutoff=parse_cutoff("2026-12-06T23:30:00+00:00"))
        self.assertEqual(a["contributing"], b["contributing"])
        self.assertEqual(a["contributing"], ["1"])

    def test_cli_match_date_before(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = build(tmp, [make_match("1", date="2026-12-07", available="2026-12-08T09:00:00+01:00")])
            argv = ["--cutoff", "2026-12-09T12:00:00+01:00", "--dir", str(d)]
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                main([*argv, "--match-date-before", "2026-12-07"])
            self.assertEqual(json.loads(buf.getvalue())["contributing"], [])
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                main([*argv, "--match-date-before", "nope"])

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
