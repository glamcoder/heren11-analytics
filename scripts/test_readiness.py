import contextlib
import datetime as dt
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import readiness
from readiness import TZ, compute

UTC = dt.timezone.utc
REPO = Path(__file__).resolve().parent.parent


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
        files[f"data/analytics/history/2026-27/{week}.json"] = {
            "cutoff_exclusive": cutoff, "source_sha256": hashlib.sha256(b"{}").hexdigest()}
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

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = readiness.main(["--root", str(self.root), "--source-revision", "abc", *args])
        return code, out.getvalue()

    def _consolidated_setup(self):
        make_root(self.root)
        put(self.root, "data/layout.json", {"version": 2})
        put(self.root, "data/analytics/video/reconciliation.json",
            {"status": "ok", "blocking": [], "matches": [{"match_id": "123", "state": "verified"}]})
        folder = self.root / "data/2026-27/matches/123"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "manifest.json").write_text('{"nevobo_match_id": "123"}')
        put(folder, "statistics.json", {
            "team": {"match_id": "123", "season": "2026-27", "source_sha256": {
                "manifest.json": hashlib.sha256((folder / "manifest.json").read_bytes()).hexdigest()}},
            "player_analysis": None,
            "player_inputs": {"player-actions.json": None, "anchors.json": None, "roster.json": None},
        })
        return folder

    def test_freshness_snapshot_and_dst_boundaries(self):
        make_root(self.root)
        env = {"GITHUB_RUN_ID": "9", "GITHUB_EVENT_NAME": "schedule", "GITHUB_RUN_ATTEMPT": "2", "GITHUB_WORKFLOW": "Sync Nevobo"}
        r = compute(self.root, self.now, self.fresh, source_revision="abc", env=env)
        self.assertTrue(r["ready"], r["blocking"])
        self.assertEqual((r["report_week"], r["fetch_age_hours"], r["source_revision"]), ("2026-W50", 1.0, "abc"))
        self.assertEqual(self.run_compute(fetched=self.now - dt.timedelta(hours=7))["blocking"], ["stale_fetch"])
        tuesday = local(2026, 12, 8, 10, 0)
        self.assertTrue(self.run_compute(now=tuesday, fetched=tuesday - dt.timedelta(hours=7))["ready"])
        self.assertEqual(self.run_compute(now=tuesday, fetched=tuesday - dt.timedelta(hours=31))["blocking"], ["stale_fetch"])
        edge = self.now - dt.timedelta(hours=6)
        self.assertTrue(self.run_compute(fetched=edge)["ready"])
        self.assertEqual(self.run_compute(fetched=edge - dt.timedelta(seconds=1))["blocking"], ["stale_fetch"])
        self.assertEqual(self.run_compute(fetched=self.now + dt.timedelta(minutes=5, seconds=1))["blocking"], ["fetch_time_in_future"])
        self.assertEqual(compute(self.root, self.now, None, source_revision="abc", env={})["blocking"], ["fetch_time_unknown"])

        (self.root / "data/analytics/history/2026-27/2026-W50.json").unlink()
        make_root(self.root, snapshot=False)
        self.assertEqual(self.run_compute()["blocking"], ["snapshot_missing"])
        put(self.root, "data/analytics/history/2026-27/2026-W50.json", {
            "cutoff_exclusive": "2026-11-30", "source_sha256": hashlib.sha256(b"{}").hexdigest()})
        self.assertEqual(self.run_compute()["blocking"], ["snapshot_cutoff_mismatch"])
        put(self.root, "data/normalized.json", {"changed": True})
        put(self.root, "data/analytics/current.json", {"warnings": [], "completed_matches": 1,
            "source_sha256": hashlib.sha256(json.dumps({"changed": True}).encode()).hexdigest()})
        put(self.root, "data/analytics/history/2026-27/2026-W50.json", {"cutoff_exclusive": "2026-12-07"})
        self.assertEqual(self.run_compute()["blocking"], ["snapshot_stale"])

        for sun, mon, week in (((2026, 3, 29), (2026, 3, 30), "2026-W14"), ((2026, 10, 25), (2026, 10, 26), "2026-W44")):
            self.assertEqual(readiness.report_week(local(*mon, 0, 30).astimezone(TZ))[1], week)
            self.assertNotEqual(readiness.report_week(local(*sun, 23, 30).astimezone(TZ))[1], week)
        make_root(self.root, week="2026-W14", cutoff="2026-03-30")
        dst_now = local(2026, 3, 30, 8, 0)
        self.assertEqual(self.run_compute(now=dst_now, fetched=dst_now - dt.timedelta(hours=1))["now_local"],
                         "2026-03-30T08:00:00+02:00")

    def test_consolidated_staleness_and_warnings(self):
        make_root(self.root, reconciliation="attention")
        self.assertEqual(self.run_compute()["blocking"], ["recording_reconciliation_attention"])
        (self.root / "data/analytics/video/reconciliation.json").unlink()
        self.assertEqual(self.run_compute()["blocking"], ["recording_reconciliation_unavailable"])

        attempted = (self.fresh - dt.timedelta(minutes=1)).isoformat()
        make_root(self.root, warnings=["X: warning"], overlay={"missing_ids": ["7"], "attempted_at": attempted, "errors": {"g": "timeout"}})
        r = self.run_compute()
        self.assertTrue(r["ready"])
        self.assertEqual(set(r["warnings"]), {"league_warnings_present", "overlay_refresh_errors", "overlay_coverage_incomplete"})
        put(self.root, "data/normalized.json", {"changed": True})
        self.assertIn("artifact_stale:data/analytics/current.json", self.run_compute()["blocking"])

        folder = self._consolidated_setup()
        stale = "artifact_stale:data/analytics/video/reconciliation.json"
        self.assertTrue(self.run_compute()["ready"])
        (folder / "manifest.json").write_text('{"nevobo_match_id": "123", "changed": true}')
        self.assertIn("artifact_stale:data/2026-27/matches/123/statistics.json", self.run_compute()["blocking"])
        (folder / "manifest.json").write_text('{"nevobo_match_id": "123"}')
        statistics = folder / "statistics.json"
        original = statistics.read_bytes()
        for malformed in (b"{", b'{"team": null}', b'{"team": {"match_id": []}}'):
            statistics.write_bytes(malformed)
            self.assertIn(stale, self.run_compute()["blocking"])
        statistics.write_bytes(original)
        valid = {"match_id": "123", "state": "verified"}
        for rows in ([valid, valid], [valid, {"match_id": "456", "state": "unknown"}], None):
            put(self.root, "data/analytics/video/reconciliation.json", {"status": "ok", "blocking": [], "matches": rows})
            self.assertIn(stale, self.run_compute()["blocking"])
        shutil.rmtree(folder)
        put(self.root, "data/analytics/video/reconciliation.json", {"status": "ok", "blocking": [], "matches": [valid]})
        self.assertEqual(self.run_compute()["blocking"], [stale])

    def test_cli_exit_codes_and_crash(self):
        make_root(self.root)
        base = ["--now", "2026-12-07T09:00:00+00:00"]
        code, out = self.run_main(*base, "--fetched-at", "2026-12-07T08:00:00Z")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("READINESS_CHECK "))
        path = self.root / "data/readiness.json"
        self.assertEqual(self.run_main("--now", "2026-12-07T10:00:00+00:00", "--carry-fetched-at")[0], 0)
        self.assertEqual(json.loads(path.read_text())["fetch_age_hours"], 2.0)
        code, out = self.run_main(*base, "--fetched-at", "2026-12-06T08:00:00Z")
        self.assertEqual(code, 10)
        self.assertIn("stale_fetch", out)
        path.unlink()
        code, out = self.run_main(*base, "--no-write")
        self.assertEqual((code, path.exists()), (10, False))
        with self.assertRaises(ValueError):
            readiness.parse_time("2026-12-07T08:00:00")

        original = readiness.compute
        readiness.compute = lambda *a, **k: 1 / 0
        self.addCleanup(setattr, readiness, "compute", original)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code, _ = self.run_main(*base, "--fetched-at", "2026-12-07T08:00:00Z")
        self.assertEqual((code, path.exists()), (2, False))
        self.assertIn("READINESS_CRASH", err.getvalue())


class PipelineIntegrationTests(unittest.TestCase):
    """Runs the real analysis scripts on a copy of the committed data, then readiness."""

    def test_real_pipeline_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("data", "raw"):
                shutil.copytree(REPO / rel, root / rel, ignore=shutil.ignore_patterns("readiness.json"))
            for cmd in (["analyze.py", "--date", "2026-12-07"], ["analyze_recordings.py"]):
                subprocess.run([sys.executable, str(REPO / "scripts" / cmd[0]), *cmd[1:]], cwd=root,
                               check=True, capture_output=True)
            result = compute(root, dt.datetime(2026, 12, 7, 9, tzinfo=UTC), dt.datetime(2026, 12, 7, 8, tzinfo=UTC),
                             source_revision="x", env={})
            self.assertTrue(result["ready"], result["blocking"])
            self.assertEqual(result["recording"]["status"], "ok")
            self.assertEqual(result["report_week"], "2026-W50")


if __name__ == "__main__":
    unittest.main()
