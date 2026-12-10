import contextlib
import datetime as dt
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import readiness
from readiness import TZ, compute

UTC = dt.timezone.utc


def local(y, m, d, hh=0, mm=0):
    return dt.datetime(y, m, d, hh, mm, tzinfo=TZ).astimezone(UTC)


def put(root, rel, value):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def make_root(root, week="2026-W50", cutoff="2026-12-07", reconciliation="ok", warnings=(), snapshot=True,
              skip=(), overlay=None):
    files = {
        "data/normalized.json": {},
        "data/analytics/current.json": {"warnings": list(warnings), "completed_matches": 38,
                                        "source_sha256": hashlib.sha256(b"{}").hexdigest()},
        "data/analytics/video/current.json": {},
        "data/metadata.json": {"last_changed_at": "2026-12-07T09:45:40+00:00"},
    }
    if snapshot:
        files[f"data/analytics/history/2026-27/{week}.json"] = {"cutoff_exclusive": cutoff}
    if reconciliation:
        files["data/analytics/video/reconciliation.json"] = {
            "status": reconciliation, "blocking": ["m1:official_changed"] if reconciliation == "attention" else []}
    if overlay is not None:
        files["data/overlay/status.json"] = overlay
    for rel, value in files.items():
        if rel not in skip:
            put(root, rel, value)


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.now = local(2026, 12, 7, 10, 0)  # Monday
        self.fresh = self.now - dt.timedelta(hours=1)

    def run_compute(self, now=None, fetched=None, **kw):
        return compute(self.root, now or self.now, fetched if fetched is not None else self.fresh,
                       source_revision="abc", env={}, **kw)

    def test_ready_when_everything_current(self):
        make_root(self.root)
        r = self.run_compute()
        self.assertTrue(r["ready"], r["blocking"])
        self.assertEqual(r["report_week"], "2026-W50")
        self.assertEqual(r["blocking"], [])
        self.assertEqual(r["fetch_age_hours"], 1.0)
        self.assertEqual(r["data_last_changed_at"], "2026-12-07T09:45:40+00:00")
        self.assertEqual(r["source_revision"], "abc")
        self.assertEqual(r["run"], {"id": None, "event": None, "attempt": None, "workflow": None})
        self.assertEqual(r["snapshot"]["cutoff_exclusive"], "2026-12-07")

    def test_run_provenance_from_environment(self):
        make_root(self.root)
        env = {"GITHUB_RUN_ID": "9", "GITHUB_EVENT_NAME": "schedule", "GITHUB_RUN_ATTEMPT": "2",
               "GITHUB_WORKFLOW": "Sync Nevobo"}
        r = compute(self.root, self.now, self.fresh, source_revision="abc", env=env)
        self.assertEqual(r["run"], {"id": "9", "event": "schedule", "attempt": "2", "workflow": "Sync Nevobo"})

    def test_monday_target_is_six_hours_other_days_thirty(self):
        make_root(self.root)
        monday = self.run_compute(fetched=self.now - dt.timedelta(hours=7))
        self.assertEqual(monday["freshness_target_hours"], 6.0)
        self.assertEqual(monday["blocking"], ["stale_fetch"])
        tuesday_now = local(2026, 12, 8, 10, 0)
        tuesday = self.run_compute(now=tuesday_now, fetched=tuesday_now - dt.timedelta(hours=7))
        self.assertEqual(tuesday["freshness_target_hours"], 30.0)
        self.assertTrue(tuesday["ready"], tuesday["blocking"])
        stale = self.run_compute(now=tuesday_now, fetched=tuesday_now - dt.timedelta(hours=31))
        self.assertEqual(stale["blocking"], ["stale_fetch"])

    def test_targets_are_configurable(self):
        make_root(self.root)
        r = self.run_compute(fetched=self.now - dt.timedelta(hours=7), monday_hours=8)
        self.assertTrue(r["ready"])
        r = self.run_compute(fetched=self.now - dt.timedelta(hours=2), monday_hours=1)
        self.assertEqual(r["blocking"], ["stale_fetch"])

    def test_fetch_time_unknown_blocks(self):
        make_root(self.root)
        r = compute(self.root, self.now, None, source_revision="abc", env={})
        self.assertEqual(r["blocking"], ["fetch_time_unknown"])
        self.assertIsNone(r["fetch_age_hours"])
        self.assertIsNone(r["last_successful_fetch_at"])

    def test_snapshot_missing_and_present(self):
        make_root(self.root, snapshot=False)
        r = self.run_compute()
        self.assertEqual(r["blocking"], ["snapshot_missing"])
        self.assertFalse(r["snapshot"]["exists"])
        # An older week's file does not satisfy the required week.
        put(self.root, "data/analytics/history/2026-27/2026-W49.json", {"cutoff_exclusive": "2026-11-30"})
        self.assertEqual(self.run_compute()["blocking"], ["snapshot_missing"])
        put(self.root, "data/analytics/history/2026-27/2026-W50.json", {"cutoff_exclusive": "2026-12-07"})
        self.assertTrue(self.run_compute()["ready"])

    def test_snapshot_cutoff_must_match_the_monday(self):
        make_root(self.root, cutoff="2026-11-30")
        self.assertEqual(self.run_compute()["blocking"], ["snapshot_cutoff_mismatch"])

    def test_week_boundary_sunday_vs_monday_local_time(self):
        make_root(self.root, week="2026-W49", cutoff="2026-11-30")
        sunday = local(2026, 12, 6, 23, 30)
        r = self.run_compute(now=sunday, fetched=sunday - dt.timedelta(hours=1))
        self.assertEqual(r["report_week"], "2026-W49")
        self.assertTrue(r["ready"], r["blocking"])
        monday = local(2026, 12, 7, 0, 30)
        r = self.run_compute(now=monday, fetched=monday - dt.timedelta(hours=1))
        self.assertEqual(r["report_week"], "2026-W50")
        self.assertEqual(r["blocking"], ["snapshot_missing"])
        self.assertEqual(r["freshness_target_hours"], 6.0)

    def test_utc_date_differs_from_local_date(self):
        # Sunday 23:30 Amsterdam (CET) is Sunday 22:30 UTC; Monday 00:30 CET is Sunday 23:30 UTC.
        monday = local(2026, 12, 7, 0, 30)
        self.assertEqual(monday.astimezone(UTC).weekday(), 6)
        self.assertEqual(readiness.report_week(monday.astimezone(TZ))[1], "2026-W50")

    def test_dst_transitions_use_local_calendar(self):
        # Last Sundays of March/October 2026 and 2027; Monday after each, 00:30 local.
        cases = [((2026, 3, 29), (2026, 3, 30), "2026-W14"), ((2026, 10, 25), (2026, 10, 26), "2026-W44"),
                 ((2027, 3, 28), (2027, 3, 29), "2027-W13"), ((2027, 10, 31), (2027, 11, 1), "2027-W44")]
        for sunday, monday, week in cases:
            with self.subTest(monday=monday):
                self.assertEqual(dt.date(*sunday).weekday(), 6)
                before = local(*sunday, 23, 30)
                after = local(*monday, 0, 30)
                prev_week = readiness.report_week(before.astimezone(TZ))
                this_week = readiness.report_week(after.astimezone(TZ))
                self.assertEqual(this_week[0], dt.date(*monday))
                self.assertEqual(this_week[1], week)
                self.assertEqual(prev_week[0], dt.date(*monday) - dt.timedelta(days=7))
                self.assertNotEqual(prev_week[1], this_week[1])

    def test_dst_monday_offsets_in_output(self):
        make_root(self.root, week="2026-W14", cutoff="2026-03-30")
        now = local(2026, 3, 30, 8, 0)  # CEST, UTC+2, the day after the clocks changed
        r = self.run_compute(now=now, fetched=now - dt.timedelta(hours=1))
        self.assertEqual(r["now_local"], "2026-03-30T08:00:00+02:00")
        self.assertEqual(r["checked_at"], "2026-03-30T06:00:00+00:00")
        self.assertEqual(r["snapshot"]["path"], "data/analytics/history/2026-27/2026-W14.json")
        self.assertTrue(r["ready"], r["blocking"])

    def test_reconciliation_states(self):
        make_root(self.root, reconciliation="attention")
        r = self.run_compute()
        self.assertEqual(r["blocking"], ["recording_reconciliation_attention"])
        self.assertEqual(r["recording"], {"status": "attention", "blocking": ["m1:official_changed"]})
        make_root(self.root, reconciliation="ok")
        r = self.run_compute()
        self.assertTrue(r["ready"])
        self.assertEqual(r["warnings"], [])
        (self.root / "data/analytics/video/reconciliation.json").unlink()
        r = self.run_compute()
        self.assertFalse(r["ready"])
        self.assertEqual(r["recording"]["status"], "unavailable")
        self.assertEqual(r["blocking"], ["recording_reconciliation_unavailable"])

    def test_missing_artifacts_are_blocking_codes(self):
        make_root(self.root, skip=("data/normalized.json", "data/analytics/video/current.json"))
        r = self.run_compute()
        self.assertEqual(r["blocking"], ["artifact_missing:data/analytics/video/current.json",
                                         "artifact_missing:data/normalized.json"])
        flags = {a["path"]: a["exists"] for a in r["required_artifacts"]}
        self.assertFalse(flags["data/normalized.json"])
        self.assertTrue(flags["data/analytics/current.json"])
        self.assertFalse(r["ready"])

    def test_invalid_json_artifact_is_blocking(self):
        make_root(self.root)
        (self.root / "data/normalized.json").write_text("{not json", encoding="utf-8")
        blocking = self.run_compute()["blocking"]
        self.assertIn("artifact_invalid:data/normalized.json", blocking)

    def test_league_warnings_warn_but_do_not_block(self):
        make_root(self.root, warnings=["X: result coverage differs from standings"])
        r = self.run_compute()
        self.assertTrue(r["ready"])
        self.assertEqual(r["warnings"], ["league_warnings_present"])
        self.assertEqual(r["league"]["warnings"], ["X: result coverage differs from standings"])
        self.assertEqual(r["league"]["completed_matches"], 38)

    def test_overlay_refresh_errors_and_staleness_warn(self):
        attempted = (self.fresh - dt.timedelta(minutes=1)).isoformat()
        make_root(self.root, overlay={"missing_ids": [], "attempted_at": attempted, "errors": {}})
        self.assertEqual(self.run_compute()["warnings"], [])
        make_root(self.root, overlay={"missing_ids": [], "attempted_at": attempted, "errors": {"games": "timeout"}})
        r = self.run_compute()
        self.assertTrue(r["ready"])
        self.assertEqual(r["warnings"], ["overlay_refresh_errors"])
        make_root(self.root, overlay={"missing_ids": ["7"], "attempted_at": attempted, "errors": {}})
        self.assertEqual(self.run_compute()["warnings"], ["overlay_coverage_incomplete"])
        old = (self.fresh - dt.timedelta(hours=5)).isoformat()
        make_root(self.root, overlay={"missing_ids": [], "attempted_at": old, "errors": {}})
        r = self.run_compute()
        self.assertTrue(r["ready"])
        self.assertEqual(r["warnings"], ["overlay_status_stale"])
        make_root(self.root, overlay={"missing_ids": []})  # legacy file without attempted_at
        self.assertEqual(self.run_compute()["warnings"], ["overlay_status_stale"])

    def test_stale_league_analytics_block(self):
        make_root(self.root)
        put(self.root, "data/normalized.json", {"changed": True})
        self.assertEqual(self.run_compute()["blocking"], ["artifact_stale:data/analytics/current.json"])

    def test_stale_recording_output_blocks(self):
        make_root(self.root)
        folder = self.root / "recordings/matches/2026-27/m1"
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text("v1")
        declared = {"manifest.json": hashlib.sha256(b"v1").hexdigest()}
        put(self.root, "data/analytics/video/matches/m1.json", {"season": "2026-27", "source_sha256": declared})
        self.assertTrue(self.run_compute()["ready"])
        (folder / "manifest.json").write_text("v2")
        self.assertEqual(self.run_compute()["blocking"], ["artifact_stale:data/analytics/video/matches/m1.json"])

    def test_fresh_until_is_fetch_plus_target(self):
        make_root(self.root)
        r = self.run_compute()
        self.assertEqual(r["fresh_until"], (self.fresh + dt.timedelta(hours=6)).isoformat())
        self.assertIsNone(compute(self.root, self.now, None, env={})["fresh_until"])

    def test_codes_are_sorted_and_output_is_deterministic(self):
        make_root(self.root, snapshot=False, reconciliation="attention", skip=("data/normalized.json",))
        a = self.run_compute(fetched=self.now - dt.timedelta(hours=9))
        b = self.run_compute(fetched=self.now - dt.timedelta(hours=9))
        self.assertEqual(a, b)
        self.assertEqual(a["blocking"], sorted(a["blocking"]))
        self.assertEqual(len(a["blocking"]), 4)

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = readiness.main(["--root", str(self.root), "--source-revision", "abc", *args])
        return code, out.getvalue()

    def test_cli_exit_codes_file_and_summary_line(self):
        make_root(self.root)
        base = ["--now", "2026-12-07T09:00:00+00:00"]
        code, out = self.run_main(*base, "--fetched-at", "2026-12-07T08:00:00Z")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("READINESS_CHECK "))
        path = self.root / "data/readiness.json"
        first = path.read_bytes()
        data = json.loads(first)
        self.assertEqual(data["schema_version"], "1.0")
        self.assertEqual(list(data), sorted(data))
        code, _ = self.run_main(*base, "--fetched-at", "2026-12-07T08:00:00Z")
        self.assertEqual(path.read_bytes(), first)  # deterministic
        code, out = self.run_main(*base, "--fetched-at", "2026-12-06T08:00:00Z")
        self.assertEqual(code, 10)  # not ready, but file still written
        self.assertFalse(json.loads(path.read_text())["ready"])
        self.assertIn("stale_fetch", out)

    def test_cli_no_write_and_missing_fetch_time(self):
        make_root(self.root)
        code, out = self.run_main("--now", "2026-12-07T09:00:00+00:00", "--no-write")
        self.assertEqual(code, 10)
        self.assertIn("fetch_time_unknown", out)
        self.assertFalse((self.root / "data/readiness.json").exists())

    def test_carry_fetched_at_reuses_previous_value(self):
        make_root(self.root)
        base = ["--now", "2026-12-07T09:00:00+00:00"]
        self.run_main(*base, "--fetched-at", "2026-12-07T08:00:00Z")
        code, _ = self.run_main("--now", "2026-12-07T10:00:00+00:00", "--carry-fetched-at")
        data = json.loads((self.root / "data/readiness.json").read_text())
        self.assertEqual(code, 0)
        self.assertEqual(data["last_successful_fetch_at"], "2026-12-07T08:00:00+00:00")
        self.assertEqual(data["fetch_age_hours"], 2.0)

    def test_crash_exits_2_and_writes_nothing(self):
        make_root(self.root)
        original = readiness.compute
        readiness.compute = lambda *a, **k: 1 / 0
        self.addCleanup(setattr, readiness, "compute", original)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code, _ = self.run_main("--now", "2026-12-07T09:00:00+00:00", "--fetched-at", "2026-12-07T08:00:00Z")
        self.assertEqual(code, 2)
        self.assertIn("READINESS_CRASH", err.getvalue())
        self.assertFalse((self.root / "data/readiness.json").exists())

    def test_naive_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            readiness.parse_time("2026-12-07T08:00:00")


if __name__ == "__main__":
    unittest.main()
