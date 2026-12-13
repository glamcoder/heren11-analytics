import io
import json
import os
import subprocess
import tempfile
import unittest
import unittest.mock as mock
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import archive_candidate as ac
import finalize_archive as fa

TEAM = "Spaarnestad HS 11"
MATCH = "777"
REC = {"manifest.json": "d" * 64}
CUT = "2026-12-10T19:00:00+01:00"
GENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com"}


def wmetrics(src, week="2026-W50", cutoff="2026-12-07"):
    return {"source_revision": src, "cutoff_exclusive": cutoff, "knowledge_cutoff": CUT,
            "completed_matches": [{"id": 1}], "weekly_changes": {"a": 1},
            "teams": {TEAM: {"reconstructed_position": 3, "season": {"points": 10, "points_per_match": 2.0}}}}


def analytics(match_id=MATCH):
    return {"match_id": match_id, "season": "2026-27", "match_date": "2026-12-04", "opponent": "Opp",
            "official_result": [1, 3], "home": True, "logged_rallies": 4, "expected_rallies": 5,
            "available_at": "2026-12-05T10:00:00+01:00", "source_sha256": REC,
            "analytical_eligibility": {"season_rate_aggregation": False}}


class Env(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.denylist = self.tmp / "denylist.txt"
        self.denylist.write_text("# test\nforbiddenword\n")
        patcher = mock.patch.dict(os.environ, {ac.DENYLIST_ENV: str(self.denylist)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.origin = self.tmp / "origin.git"
        self.repo = self.tmp / "work"
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.git(self.tmp, "clone", "-q", str(self.origin), str(self.repo))
        self.git(self.repo, "checkout", "-q", "-b", "main")
        # Existing, finalized weekly archive on main plus analytics and site assets.
        old = self.repo / "reports" / "2026-27" / "2026-W49"
        old.mkdir(parents=True)
        (old / "metrics.json").write_text(json.dumps(wmetrics("a" * 40, cutoff="2026-11-30")))
        (old / "report.html").write_text("<html>old</html>")
        (old / "report.md").write_text("old")
        fa.finalize(old, {"authoring_skill_revision": "b" * 40, "generated_at": "2026-12-01T10:00:00Z"})
        (self.repo / "site").mkdir()
        (self.repo / "site" / "style.css").write_text("body{}")
        vid = self.repo / "data" / "analytics" / "video"
        (vid / "matches").mkdir(parents=True)
        (vid / "matches" / f"{MATCH}.json").write_text(json.dumps(analytics()))
        self.write_recon("verified", [])
        hist = self.repo / "data" / "analytics" / "history" / "2026-27"
        hist.mkdir(parents=True)
        (hist / "2026-W50.json").write_text(json.dumps({"cutoff_exclusive": "2026-12-07", **{k: v for k, v in wmetrics("x").items() if k in ("teams", "completed_matches", "weekly_changes")}}))
        self.base = self.commit("main base")
        self.git(self.repo, "push", "-q", "origin", "main")
        self.git(self.repo, "fetch", "-q", "origin")

    def write_recon(self, state, quarantined):
        vid = self.repo / "data" / "analytics" / "video"
        (vid / "reconciliation.json").write_text(json.dumps({"matches": [{"match_id": MATCH, "state": state}]}))
        (vid / "current.json").write_text(json.dumps({"quarantined_match_ids": quarantined}))

    def git(self, cwd, *args):
        r = subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=cwd, capture_output=True, text=True,
                           env={**os.environ, **GENV})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def commit(self, msg):
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", msg)
        return self.git(self.repo, "rev-parse", "HEAD")

    def request(self, archive, mode="validate", **over):
        kind = "week" if archive.startswith("reports") else "match"
        fields = {"generated_at": "2026-12-11T10:00:00Z", "authoring_skill_revision": self.base, "checked_at": "2026-12-11T09:00:00Z",
                  ("knowledge_cutoff" if kind == "week" else "evidence_cutoff"): CUT, "qa": {"browser": "checked"}}
        req = {"schema_version": "1.0", "archive": archive, "base_revision": self.base, "mode": mode, "fields": fields}
        req.update(over)
        return req

    def week_files(self, folder="reports/2026-27/2026-W50", metrics=None):
        return {f"{folder}/report.html": "<html>w50</html>", f"{folder}/report.md": "w50",
                f"{folder}/metrics.json": json.dumps(metrics or wmetrics(self.base))}

    def match_files(self, folder=f"match-reviews/2026-27/{MATCH}", **over):
        m = {**analytics(), "source_revision": self.base, "recording_sha256": REC, **over}
        return {f"{folder}/report.html": "<html>m</html>", f"{folder}/report.md": "m",
                f"{folder}/metrics.json": json.dumps(m)}

    def candidate(self, files, request, branch="archive/test", base=None, extra=None):
        """Commit files (str/bytes, None deletes) on a branch cut from base; returns the sha."""
        self.git(self.repo, "checkout", "-q", "-B", branch, base or self.base)
        try:
            allf = dict(files, **(extra or {}))
            if request is not None:
                allf["archive-request.json"] = json.dumps(request)
            for rel, content in allf.items():
                p = self.repo / rel
                if content is None:
                    p.unlink()
                    continue
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(content if isinstance(content, bytes) else content.encode())
            return self.commit("candidate")
        finally:
            self.git(self.repo, "checkout", "-q", "main")

    def validate(self, sha, main_ref="origin/main"):
        return ac.validate(str(self.repo), sha, main_ref)

    def week_ok(self, **kw):
        files = self.week_files()
        return self.candidate(files, self.request("reports/2026-27/2026-W50", **kw))

    def assertRejected(self, res, fragment):
        self.assertFalse(res["ok"], res)
        self.assertTrue(any(fragment in e for e in res["errors"]), res["errors"])


class AcceptTests(Env):
    def test_valid_week_candidate_matches_finalizer_output(self):
        sha = self.week_ok()
        res = self.validate(sha)
        self.assertTrue(res["ok"], res)
        self.assertEqual((res["kind"], res["mode"], res["base_revision"], res["main_sha"]),
                         ("week", "validate", self.base, self.base))
        meta = json.loads(res["metadata"])
        self.assertEqual(meta["week"], "2026-W50")
        self.assertEqual(meta["edition"], "original")
        self.assertEqual(meta["knowledge_cutoff"], CUT)
        self.assertEqual(meta["qa"], {"browser": "checked"})
        # Independent finalize run on a plain copy yields identical bytes.
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "reports" / "2026-27" / "2026-W50"
            f.mkdir(parents=True)
            for rel, content in self.week_files().items():
                (f / Path(rel).name).write_text(content)
            fa.finalize(f, {"generated_at": "2026-12-11T10:00:00Z", "authoring_skill_revision": self.base,
                            "checked_at": "2026-12-11T09:00:00Z", "knowledge_cutoff": CUT, "qa": {"browser": "checked"}})
            self.assertEqual((f / "metadata.json").read_text(), res["metadata"])
        self.assertEqual(sorted(res["sha256"]), ["metrics.json", "report.html", "report.md"])

    def test_valid_match_candidate(self):
        sha = self.candidate(self.match_files(), self.request(f"match-reviews/2026-27/{MATCH}"))
        res = self.validate(sha)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["kind"], "match")
        meta = json.loads(res["metadata"])
        self.assertEqual(meta["publication_scope"], "team_only")
        self.assertEqual(meta["recording_sha256"], REC)
        self.assertEqual(meta["evidence_cutoff"], CUT)

    def test_independent_player_data_remote_author_without_existing_report(self):
        import csv
        import datetime as dt
        from analyze_recordings import FIELDS_V11, write_player_products

        fixture = Path(__file__).parent / "fixtures/player_pilot"
        manifest = json.loads((fixture / "manifest.json").read_bytes())
        mid, season = manifest["nevobo_match_id"], manifest["season"]
        export = self.repo / "recordings/matches" / season / mid
        evidence = self.repo / "recordings/player-evidence" / season / mid
        video = self.repo / "data/analytics/video"
        src = video / "matches" / (mid + ".json")
        for directory in (export, evidence):
            directory.mkdir(parents=True)
        with (export / "rallies.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, FIELDS_V11)
            writer.writeheader()
            us = them = 0
            for row in csv.DictReader((fixture / "rallies.csv").read_text().splitlines()):
                row.update(score_us_before=us, score_them_before=them)
                us += row["winner"] == "us"
                them += row["winner"] == "them"
                writer.writerow(dict(row, score_us_after=us, score_them_after=them))
        manifest["sha256"]["rallies.csv"] = fa.digest(export / "rallies.csv")
        (export / "manifest.json").write_text(json.dumps(manifest))
        team = json.loads((fixture / "match.json").read_bytes())
        team.update(official_result=[3, 0], available_at="2026-12-05T10:00:00+01:00",
                    match_date="2026-12-04", opponent="Synthetic", home=True)
        team["source_sha256"] = {name: fa.digest(export / name) for name in ("manifest.json", "rallies.csv")}
        src.write_text(json.dumps(team))
        actions = json.loads((fixture / "actions.json").read_bytes())
        actions["source_sha256"] = {**team["source_sha256"], "match.json": fa.digest(src)}
        (evidence / "player-actions.json").write_text(json.dumps(actions))
        (evidence / "anchors.json").write_text(json.dumps({
            "schema_version": "pilot-0.2", "match_id": mid, "sets": {},
            "source_sha256": {"match.json": fa.digest(src), "rallies.csv": fa.digest(export / "rallies.csv")}}))
        (video / "reconciliation.json").write_text(json.dumps({"matches": [{"match_id": mid, "state": "verified"}]}))
        self.assertTrue(write_player_products(self.repo / "recordings/matches", video, [team]))
        product = json.loads((video / "player-analysis" / (mid + ".json")).read_bytes())
        folder = f"match-reviews/{season}/{mid}"
        self.assertFalse((self.repo / folder).exists())
        self.base = self.commit("processor published data only")
        self.git(self.repo, "push", "-q", "origin", "main")
        self.git(self.repo, "fetch", "-q", "origin")
        metrics = {**team, "source_revision": self.base, "recording_sha256": team["source_sha256"],
                   "player_analysis": product}
        req = self.request(folder)
        req["fields"]["evidence_cutoff"] = dt.datetime.now(dt.timezone.utc).isoformat()
        req["fields"]["generated_at"] = req["fields"]["evidence_cutoff"]
        files = {f"{folder}/report.html": "<html>Independent review</html>",
                 f"{folder}/report.md": "Independent review", f"{folder}/metrics.json": json.dumps(metrics)}
        sha = self.candidate(files, req)
        result = self.validate(sha)
        self.assertTrue(result["ok"], result)
        self.assertEqual(json.loads(result["metadata"])["publication_scope"], "team_and_hs11_players")
        # A report author cannot alter the independent calculated product.
        metrics["player_analysis"]["players"]["players"][0]["skills"]["serve"]["eligible_attempts"] = 999
        files[f"{folder}/metrics.json"] = json.dumps(metrics)
        self.assertRejected(self.validate(self.candidate(files, req)), "independent data product")

    def test_cli_validate_writes_result_and_metadata(self):
        sha = self.week_ok()
        out = self.tmp / "out"
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = ac.main(["validate", "--repo", str(self.repo), "--candidate-sha", sha, "--main-ref", "origin/main",
                          "--out-dir", str(out)])
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads((out / "result.json").read_text())["ok"])
        self.assertEqual((out / "metadata.json").read_text(), json.loads(buf.getvalue())["metadata"])

    def test_cli_rejection_exit_code_and_no_metadata(self):
        sha = self.candidate(self.week_files(), self.request("reports/2026-27/2026-W50"),
                             extra={"scripts/x.py": "print(1)"})
        out = self.tmp / "out"
        with redirect_stdout(io.StringIO()):
            rc = ac.main(["validate", "--repo", str(self.repo), "--candidate-sha", sha, "--out-dir", str(out)])
        self.assertEqual(rc, 1)
        self.assertFalse((out / "metadata.json").exists())

    def test_cli_internal_error_exit_code(self):
        with redirect_stderr(io.StringIO()):
            rc = ac.main(["validate", "--repo", str(self.repo), "--candidate-sha", self.base, "--main-ref", "no-such-ref"])
        self.assertEqual(rc, 2)

    def test_candidate_code_is_never_executed(self):
        marker = self.tmp / "executed"
        evil = f"open({str(marker)!r}, 'w').write('x')\n"
        sha = self.candidate(self.week_files(), self.request("reports/2026-27/2026-W50"),
                             extra={"scripts/finalize_archive.py": evil, "scripts/build_site.py": evil})
        self.assertFalse(self.validate(sha)["ok"])
        self.assertFalse(marker.exists())


class RejectTests(Env):
    def check(self, files, request, fragment, **kw):
        res = self.validate(self.candidate(files, request, **kw))
        self.assertRejected(res, fragment)
        self.assertIsNone(res["metadata"])
        return res

    def req(self, **kw):
        return self.request("reports/2026-27/2026-W50", **kw)

    def test_extra_files_anywhere(self):
        for rel in ("scripts/x.py", ".github/workflows/y.yml", "reports/2026-27/2026-W50/extra.txt", "README.md"):
            with self.subTest(rel):
                self.check(self.week_files(), self.req(), "Unexpected change", extra={rel: "x"})

    def test_metadata_json_included(self):
        self.check(self.week_files(), self.req(), "Unexpected change",
                   extra={"reports/2026-27/2026-W50/metadata.json": "{}"})

    def test_modification_of_existing_archive(self):
        files = {"reports/2026-27/2026-W49/report.md": "edited"}
        res = self.validate(self.candidate(files, self.request("reports/2026-27/2026-W49")))
        self.assertFalse(res["ok"])
        self.assertTrue(any("already exists on the main branch" in e for e in res["errors"]))

    def test_archive_already_on_main(self):
        files = self.week_files("reports/2026-27/2026-W49", wmetrics(self.base, cutoff="2026-11-30"))
        res = self.validate(self.candidate(files, self.request("reports/2026-27/2026-W49")))
        self.assertRejected(res, "already exists on the main branch")

    def test_base_revision_not_ancestor(self):
        other = self.tmp / "other"
        self.git(self.tmp, "clone", "-q", str(self.origin), str(other))
        self.git(other, "checkout", "-q", "-b", "side")
        (other / "z.txt").write_text("z")
        self.git(other, "add", "-A")
        self.git(other, "commit", "-q", "-m", "side")
        side = self.git(other, "rev-parse", "HEAD")
        self.git(self.repo, "fetch", "-q", str(other), "side")
        self.check(self.week_files(), self.req(base_revision=side), "base_revision is not on the main branch history")

    def test_unknown_request_key(self):
        self.check(self.week_files(), self.req(extra_key=1), "Unknown archive-request.json keys")

    def test_reserved_fields(self):
        for name in ("sha256", "source_revision", "week", "match_id", "recording_sha256", "previous_revision"):
            with self.subTest(name):
                req = self.req()
                req["fields"][name] = "x"
                self.check(self.week_files(), req, "Reserved or unsupported field")

    def test_wrong_kind_cutoff_field_rejected(self):
        req = self.req()
        req["fields"]["evidence_cutoff"] = CUT
        self.check(self.week_files(), req, "Reserved or unsupported field")

    def test_revised_edition_rejected(self):
        req = self.req()
        req["fields"]["edition"] = "revised"
        self.check(self.week_files(), req, "Only the original edition")

    def test_original_edition_field_accepted(self):
        req = self.req()
        req["fields"]["edition"] = "original"
        self.assertTrue(self.validate(self.candidate(self.week_files(), req))["ok"])

    def test_symlink_rejected(self):
        files = self.week_files()
        sha_files = {k: v for k, v in files.items() if not k.endswith("report.md")}
        self.git(self.repo, "checkout", "-q", "-B", "archive/link", self.base)
        for rel, c in sha_files.items():
            p = self.repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(c)
        os.symlink("report.html", self.repo / "reports/2026-27/2026-W50/report.md")
        (self.repo / "archive-request.json").write_text(json.dumps(self.req()))
        sha = self.commit("link")
        self.git(self.repo, "checkout", "-q", "main")
        res = self.validate(sha)
        self.assertRejected(res, "Not a regular file")

    def test_executable_rejected(self):
        self.git(self.repo, "checkout", "-q", "-B", "archive/exec", self.base)
        for rel, c in self.week_files().items():
            p = self.repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(c)
        os.chmod(self.repo / "reports/2026-27/2026-W50/report.md", 0o755)
        (self.repo / "archive-request.json").write_text(json.dumps(self.req()))
        sha = self.commit("exec")
        self.git(self.repo, "checkout", "-q", "main")
        self.assertRejected(self.validate(sha), "Not a regular file")

    def test_non_utf8_rejected(self):
        files = self.week_files()
        files["reports/2026-27/2026-W50/report.md"] = b"\xff\xfe\x00bad"
        self.check(files, self.req(), "not valid UTF-8")

    def test_oversized_rejected(self):
        files = self.week_files()
        files["reports/2026-27/2026-W50/report.md"] = "x" * (3 * 1024 * 1024 + 1)
        self.check(files, self.req(), "3 MB limit")

    def test_missing_request_file(self):
        self.check(self.week_files(), None, "Missing archive-request.json")

    def test_missing_archive_file(self):
        files = self.week_files()
        del files["reports/2026-27/2026-W50/report.md"]
        self.check(files, self.req(), "Missing archive file")

    def test_path_traversal_and_bad_archive_paths(self):
        for archive in ("reports/2026-27/../../scripts", "reports/2026-27/2026-W50/", "reports/2026-27/2026-W50/../x",
                        "match-reviews/2026-27/12a", "other/2026-27/2026-W50", "reports/2026-27/２０２６-W50"):
            with self.subTest(archive):
                res = self.validate(self.candidate(self.week_files(), self.request(archive)))
                self.assertRejected(res, "archive must be")

    def test_match_player_evidence_must_be_on_main(self):
        files = self.match_files(player_analysis={"evidence_revision": "f" * 40})
        self.check(files, self.request(f"match-reviews/2026-27/{MATCH}"), "Player evidence revision")

    def test_remote_player_archive_rejects_unpromoted_pilot_inputs(self):
        folder = f"match-reviews/2026-27/{MATCH}"
        req = self.request(folder)
        for directory in (f"recordings/pilots/2026-27/{MATCH}/review", f"recordings/matches/2026-27/{MATCH}",
                          f"recordings/player-evidence/2026-27/{MATCH}/other", "recordings/player-evidence/2026-27/888"):
            with self.subTest(directory=directory):
                files = self.match_files(player_analysis={"evidence_revision": self.base, "evidence_directory": directory})
                self.check(files, req, "requires production evidence")

    def test_remote_player_archive_accepts_exact_production_directory_for_regeneration(self):
        folder = f"match-reviews/2026-27/{MATCH}"
        fields = self.request(folder)["fields"]
        files = self.match_files(player_analysis={"evidence_revision": self.base,
                                 "evidence_directory": f"recordings/player-evidence/2026-27/{MATCH}"})
        raw = files[f"{folder}/metrics.json"].encode()
        errors = []
        ac.check_match(json.loads(raw), raw, MATCH, fields, self.repo, self.base, {self.base}, errors.append)
        self.assertEqual(errors, [])

    def test_match_metrics_mismatch_with_analytics(self):
        files = self.match_files(opponent="Someone Else")
        self.check(files, self.request(f"match-reviews/2026-27/{MATCH}"), "does not match data/analytics")

    def test_match_recording_sha_mismatch(self):
        files = self.match_files(recording_sha256={"manifest.json": "e" * 64})
        self.check(files, self.request(f"match-reviews/2026-27/{MATCH}"), "recording_sha256")

    def test_match_not_verified(self):
        self.write_recon("rejected", [])
        self.base = self.commit("unverified")
        self.git(self.repo, "push", "-q", "origin", "main")
        self.git(self.repo, "fetch", "-q", "origin")
        self.check(self.match_files(), self.request(f"match-reviews/2026-27/{MATCH}"), "not verified")

    def test_match_quarantined(self):
        self.write_recon("verified", [MATCH])
        self.base = self.commit("quarantined")
        self.git(self.repo, "push", "-q", "origin", "main")
        self.git(self.repo, "fetch", "-q", "origin")
        self.check(self.match_files(), self.request(f"match-reviews/2026-27/{MATCH}"), "quarantined")

    def test_match_source_revision_not_on_main(self):
        files = self.match_files(source_revision="f" * 40)
        self.check(files, self.request(f"match-reviews/2026-27/{MATCH}"), "not a commit on the main branch")

    def test_week_source_revision_not_on_main(self):
        self.check(self.week_files(metrics=wmetrics("f" * 40)), self.req(), "not a commit on the main branch")

    def test_knowledge_cutoff_disagreement(self):
        req = self.req()
        req["fields"]["knowledge_cutoff"] = "2026-12-10T20:00:00+01:00"
        self.check(self.week_files(), req, "knowledge_cutoff disagrees")

    def test_naive_cutoff_rejected(self):
        req = self.req()
        req["fields"]["knowledge_cutoff"] = "2026-12-10T19:00:00"
        self.check(self.week_files(), req, "offset-aware")

    def test_missing_required_fields(self):
        req = self.req()
        del req["fields"]["generated_at"]
        self.check(self.week_files(), req, "Missing required field")

    def test_weekly_standings_must_match_snapshot(self):
        for position, points in ((3, 99), ("<b>1</b>", 10), (3, "<i>x</i>")):
            with self.subTest(position=position, points=points):
                m = wmetrics(self.base)
                m["teams"][TEAM]["reconstructed_position"] = position
                m["teams"][TEAM]["season"]["points"] = points
                self.check(self.week_files(metrics=m), self.req(), "standings do not match the league snapshot")

    def test_weekly_snapshot_missing_rejected(self):
        files = self.week_files("reports/2026-27/2026-W51", wmetrics(self.base, cutoff="2026-12-14"))
        res = self.validate(self.candidate(files, self.request("reports/2026-27/2026-W51")))
        self.assertRejected(res, "standings do not match the league snapshot")

    def test_unknown_key_value_never_echoed(self):
        res = self.validate(self.candidate(self.week_files(), self.req(**{"private-marker": 1})))
        self.assertFalse(res["ok"])
        self.assertNotIn("private-marker", json.dumps(res))

    def test_non_finite_numbers_rejected(self):
        req = self.req()
        sha = self.candidate(self.week_files(), req)
        for where in ("request", "metrics"):
            with self.subTest(where):
                if where == "request":
                    raw = json.dumps(req).replace('"browser": "checked"', '"browser": 1e400')
                    files, request = self.week_files(), None
                    sha = self.candidate(files, None, extra={"archive-request.json": raw})
                else:
                    raw = json.dumps(wmetrics(self.base)).replace('"points": 10', '"points": 1e400')
                    sha = self.candidate({**self.week_files(), "reports/2026-27/2026-W50/metrics.json": raw}, req)
                self.assertFalse(self.validate(sha)["ok"])

    def test_source_revision_on_merged_side_branch_rejected(self):
        other = self.tmp / "other"
        self.git(self.tmp, "clone", "-q", str(self.origin), str(other))
        self.git(other, "checkout", "-q", "-b", "side")
        (other / "side.txt").write_text("s")
        self.git(other, "add", "-A")
        self.git(other, "commit", "-q", "-m", "side")
        side = self.git(other, "rev-parse", "HEAD")
        (other / "side.txt").unlink()
        self.git(other, "add", "-A")
        self.git(other, "commit", "-q", "-m", "undo")
        self.git(other, "checkout", "-q", "main")
        self.git(other, "merge", "-q", "--no-ff", "-m", "merge", "side")
        self.git(other, "push", "-q", "origin", "main")
        tip = self.git(other, "rev-parse", "HEAD")
        self.git(self.repo, "fetch", "-q", "origin")
        res = self.validate(self.candidate(self.week_files(metrics=wmetrics(side)), self.req(base_revision=tip), base=tip))
        self.assertRejected(res, "source_revision is not a commit on the main branch")

    def test_evidence_cutoff_before_availability_rejected(self):
        req = self.request(f"match-reviews/2026-27/{MATCH}")
        req["fields"]["evidence_cutoff"] = "2026-12-01T00:00:00+01:00"
        self.check(self.match_files(), req, "not available at the evidence_cutoff")

    def test_future_cutoff_rejected(self):
        far = "2099-01-01T00:00:00+01:00"
        req = self.req()
        req["fields"]["knowledge_cutoff"] = far
        m = wmetrics(self.base)
        m["knowledge_cutoff"] = far
        self.check(self.week_files(metrics=m), req, "must not be in the future")

    def test_weekly_deep_equality_with_snapshot(self):
        for key, value in (("completed_matches", [{"id": 2}]), ("weekly_changes", {"a": True})):
            with self.subTest(key):
                m = wmetrics(self.base)
                m[key] = value
                res = self.validate(self.candidate(self.week_files(metrics=m), self.req()))
                self.assertRejected(res, f"differs from the league snapshot at source_revision in: {key}")

    def test_same_value_numeric_copy_semantics(self):
        from decimal import Decimal
        self.assertTrue(ac.same_value({"ppm": 4}, {"ppm": Decimal("4.0")}))   # W50 metrics wrote 4 for 4.0
        self.assertTrue(ac.same_value([1, Decimal("2.50")], [Decimal("1.0"), Decimal("2.5")]))
        self.assertFalse(ac.same_value(4, Decimal("4.1")))
        self.assertFalse(ac.same_value("4", 4))
        self.assertFalse(ac.same_value(True, 1))
        self.assertFalse(ac.same_value(None, 0))
        self.assertFalse(ac.same_value({"a": 1}, {"a": 1, "b": 2}))

    def test_same_value_keeps_decimal_precision(self):
        import finalize_archive as fa
        a = fa._exact_json(b'{"ppm": 2.0000000000000001}')
        b = fa._exact_json(b'{"ppm": 2.0}')
        self.assertEqual(float(a["ppm"]), float(b["ppm"]))  # would collide after float conversion
        self.assertFalse(ac.same_value(a, b))
        self.assertTrue(ac.same_value(fa._exact_json(b'{"ppm": 2}'), b))

    def test_weekly_integer_copy_of_float_is_accepted(self):
        m = wmetrics(self.base)
        snap_has_float = False
        def ints(v):
            nonlocal snap_has_float
            if isinstance(v, float) and v == int(v):
                snap_has_float = True
                return int(v)
            if isinstance(v, dict):
                return {k: ints(x) for k, x in v.items()}
            if isinstance(v, list):
                return [ints(x) for x in v]
            return v
        m = ints(m)
        if not snap_has_float:
            self.skipTest("fixture snapshot has no integral float")
        res = self.validate(self.candidate(self.week_files(metrics=m), self.req()))
        self.assertTrue(res["ok"], res)

    def test_publish_requires_denylist_but_validate_only_warns(self):
        sha = self.week_ok(mode="publish")
        self.git(self.repo, "push", "-q", "origin", f"{sha}:refs/heads/archive/test")
        with mock.patch.dict(os.environ, {ac.DENYLIST_ENV: str(self.tmp / "missing.txt")}):
            res = self.validate(sha)
            self.assertTrue(res["ok"], res)
            self.assertTrue(any("Denylist not available" in w for w in res["warnings"]))
            commit, res = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "m", "archive/test")
            self.assertIsNone(commit)
            self.assertRejected(res, "privacy denylist unavailable; publication refused")
        self.assertEqual(self.git(self.origin, "rev-parse", "main"), self.base)

    def test_rejected_result_carries_no_metadata(self):
        req = self.req()
        req["fields"]["qa"] = {"note": "has forbiddenword inside"}
        out = self.tmp / "out"
        res = self.validate(self.candidate(self.week_files(), req))
        self.assertFalse(res["ok"])
        ac.write_result(out, res)
        written = json.loads((out / "result.json").read_text())
        self.assertIsNone(written["metadata"])
        self.assertEqual(written["sha256"], {})
        self.assertNotIn("forbiddenword", (out / "result.json").read_text())
        self.assertFalse((out / "metadata.json").exists())

    def test_message_never_echoes_contents(self):
        files = self.week_files()
        files["reports/2026-27/2026-W50/metrics.json"] = '{"secret-token-123": '
        res = self.validate(self.candidate(files, self.req()))
        self.assertFalse(res["ok"])
        self.assertNotIn("secret-token-123", json.dumps(res))

    def test_privacy_denylist_hit_blocks(self):
        files = self.week_files()
        files["reports/2026-27/2026-W50/report.md"] = "text forbiddenword here"
        res = self.validate(self.candidate(files, self.req()))
        self.assertRejected(res, "Privacy tripwire: denylist term in reports/2026-27/2026-W50/report.md:1")
        self.assertNotIn("forbiddenword", json.dumps(res))

    def test_health_keyword_is_warning_only(self):
        files = self.week_files()
        files["reports/2026-27/2026-W50/report.md"] = "an injury note"
        res = self.validate(self.candidate(files, self.req()))
        self.assertTrue(res["ok"], res)
        self.assertTrue(any("Health keyword" in w for w in res["warnings"]))


class PublishTests(Env):
    def week_pub(self):
        sha = self.week_ok(mode="publish")
        self.git(self.repo, "push", "-q", "origin", f"{sha}:refs/heads/archive/test")
        return sha

    def origin_log(self):
        return self.git(self.origin, "log", "--format=%H %P %an", "main").splitlines()

    def test_publish_single_linear_commit_with_four_files(self):
        sha = self.week_pub()
        commit, res = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "Publish archive", "archive/test")
        self.assertTrue(res["ok"])
        self.assertEqual(self.git(self.origin, "rev-parse", "main"), commit)
        self.assertEqual(self.git(self.origin, "rev-parse", f"{commit}^"), self.base)
        files = self.git(self.origin, "diff", "--name-status", self.base, commit).splitlines()
        self.assertEqual(sorted(l.split("\t") [1] for l in files), [
            f"reports/2026-27/2026-W50/{n}" for n in ("metadata.json", "metrics.json", "report.html", "report.md")])
        self.assertTrue(all(l.startswith("A\t") for l in files))  # archive-request.json is never copied
        self.assertEqual(self.git(self.origin, "log", "-1", "--format=%an", "main"), "github-actions[bot]")
        self.assertEqual(self.git(self.origin, "show", f"{commit}:reports/2026-27/2026-W50/metadata.json") + "\n", res["metadata"])
        self.assertIn(f"Archive-Candidate: {sha}", self.git(self.origin, "log", "-1", "--format=%B", "main"))

    def test_publish_retries_when_tip_moves_with_unrelated_commit(self):
        sha = self.week_pub()
        other = self.tmp / "other"
        self.git(self.tmp, "clone", "-q", str(self.origin), str(other))
        (other / "unrelated.txt").write_text("u")
        self.git(other, "add", "-A")
        self.git(other, "commit", "-q", "-m", "unrelated")
        self.git(other, "push", "-q", "origin", "main")
        moved = self.git(other, "rev-parse", "HEAD")
        commit, res = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "Publish archive", "archive/test")
        self.assertTrue(res["ok"])
        self.assertEqual(self.git(self.origin, "rev-parse", f"{commit}^"), moved)
        self.assertEqual(self.git(self.origin, "rev-list", "--count", "--merges", "main"), "0")
        self.assertEqual(self.git(self.origin, "rev-list", "--count", f"{self.base}..main"), "2")

    def test_publish_retry_after_rejected_push(self):
        sha = self.week_pub()
        hook = self.origin / "hooks" / "pre-receive"
        counter = self.tmp / "count"
        hook.write_text(f"#!/bin/sh\nif [ ! -e {counter} ]; then touch {counter}; echo racing >&2; exit 1; fi\n")
        hook.chmod(0o755)
        commit, res = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "Publish archive", "archive/test")
        self.assertTrue(counter.exists())
        self.assertEqual(self.git(self.origin, "rev-parse", "main"), commit)

    def test_publish_gives_up_after_max_attempts(self):
        sha = self.week_pub()
        hook = self.origin / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        with self.assertRaises(ac.Internal):
            ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 2, "Publish archive", "archive/test")
        self.assertEqual(self.git(self.origin, "rev-parse", "main"), self.base)

    def test_publish_refuses_when_folder_appears_on_main_after_validate(self):
        sha = self.week_pub()
        self.assertTrue(self.validate(sha)["ok"])
        other = self.tmp / "other"
        self.git(self.tmp, "clone", "-q", str(self.origin), str(other))
        for rel, c in self.week_files().items():
            p = other / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(c + " competing")
        self.git(other, "add", "-A")
        self.git(other, "commit", "-q", "-m", "competing archive")
        self.git(other, "push", "-q", "origin", "main")
        tip = self.git(other, "rev-parse", "HEAD")
        commit, res = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "Publish archive", "archive/test")
        self.assertIsNone(commit)
        self.assertRejected(res, "already exists on the main branch")
        self.assertEqual(self.git(self.origin, "rev-parse", "main"), tip)

    def test_publish_rejects_invalid_candidate_without_pushing(self):
        sha = self.candidate(self.week_files(), self.request("reports/2026-27/2026-W50", mode="publish"),
                             extra={"scripts/x.py": "x"})
        self.git(self.repo, "push", "-q", "origin", f"{sha}:refs/heads/archive/test")
        commit, res = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "m", "archive/test")
        self.assertIsNone(commit)
        self.assertFalse(res["ok"])
        self.assertEqual(self.git(self.origin, "rev-parse", "main"), self.base)

    def test_publish_refuses_stale_candidate_branch(self):
        sha = self.week_pub()
        newer = self.candidate(self.week_files(), self.request("reports/2026-27/2026-W50", mode="publish"),
                               branch="archive/newer", extra={"notes.txt": "n"})
        self.git(self.repo, "push", "-q", "-f", "origin", f"{newer}:refs/heads/archive/test")
        commit, res = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "m", "archive/test")
        self.assertIsNone(commit)
        self.assertRejected(res, "Stale candidate")
        self.assertEqual(self.git(self.origin, "rev-parse", "main"), self.base)

    def test_publish_is_idempotent_after_success(self):
        sha = self.week_pub()
        first, _ = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "m", "archive/test")
        again, res = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "m", "archive/test")
        self.assertEqual(first, again)
        self.assertTrue(res["ok"])
        self.assertEqual(sorted(res["sha256"]), ["metrics.json", "report.html", "report.md"])
        self.assertEqual(self.git(self.origin, "rev-list", "--count", f"{self.base}..main"), "1")

    def test_existing_different_folder_still_rejected(self):
        sha = self.week_pub()
        other = self.tmp / "other"
        self.git(self.tmp, "clone", "-q", str(self.origin), str(other))
        for rel, c in self.week_files().items():
            p = other / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(c + "different")
        self.git(other, "add", "-A")
        self.git(other, "commit", "-q", "-m", "other")
        self.git(other, "push", "-q", "origin", "main")
        commit, res = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "m", "archive/test")
        self.assertIsNone(commit)
        self.assertRejected(res, "already exists")

    def test_dry_run_never_checks_out_the_candidate(self):
        sha = self.week_ok()
        self.git(self.repo, "push", "-q", "origin", f"{sha}:refs/heads/archive/test")
        seen = []
        real = ac.temp_worktree

        def spy(repo, rev):
            seen.append(rev)
            return real(repo, rev)
        with mock.patch.object(ac, "temp_worktree", spy):
            ac.dry_run_commit(str(self.repo), sha, "origin/main", "origin", "archive/test", "m")
        self.assertNotIn(sha, seen)
        self.assertEqual(seen, [self.base])

    def test_pr_check_runs_before_each_push_and_blocks_closed_pr(self):
        sha = self.week_pub()
        calls = []

        def closed(candidate_sha, branch):
            calls.append((candidate_sha, branch))
            return False
        commit, res = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "m", "archive/test", closed)
        self.assertIsNone(commit)
        self.assertRejected(res, "Stale candidate: the pull request")
        self.assertEqual(calls, [(sha, "archive/test")])
        self.assertEqual(self.git(self.origin, "rev-parse", "main"), self.base)
        commit, res = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "m", "archive/test", lambda a, b: True)
        self.assertTrue(res["ok"])
        self.assertIsNotNone(commit)

    def test_default_gh_pr_check_requires_open_main_head_and_ref(self):
        good = {"state": "open", "base": {"ref": "main"}, "head": {"sha": "a" * 40, "ref": "archive/test"}}

        def run(payload, rc=0):
            return mock.Mock(returncode=rc, stdout=json.dumps(payload).encode())
        check = ac.gh_pr_check("o/r", 7, "main")
        cases = [(good, True), ({**good, "state": "closed"}, False), ({**good, "base": {"ref": "dev"}}, False),
                 ({**good, "head": {"sha": "b" * 40, "ref": "archive/test"}}, False),
                 ({**good, "head": {"sha": "a" * 40, "ref": "archive/other"}}, False), ({}, False)]
        for payload, expected in cases:
            with mock.patch.object(ac.subprocess, "run", return_value=run(payload)) as m:
                self.assertEqual(check("a" * 40, "archive/test"), expected, payload)
                self.assertEqual(m.call_args[0][0], ["gh", "api", "repos/o/r/pulls/7"])
        with mock.patch.object(ac.subprocess, "run", return_value=run({}, rc=1)):
            self.assertFalse(check("a" * 40, "archive/test"))

    def test_workflow_equivalent_recovery_after_partial_publication(self):
        sha = self.week_pub()
        first, _ = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "m", "archive/test")
        # Pages dispatch failed; the workflow reruns: validate against the new main tip, then publish.
        self.git(self.repo, "fetch", "-q", "origin")
        res = self.validate(sha)
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["already_published"])
        self.assertEqual(res["main_commit"], first)
        out = self.tmp / "rerun"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(ac.main(["validate", "--repo", str(self.repo), "--candidate-sha", sha, "--out-dir", str(out)]), 0)
        self.assertTrue(json.loads((out / "result.json").read_text())["already_published"])
        again, res2 = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "m", "archive/test", lambda a, b: True)
        self.assertEqual(again, first)
        self.assertTrue(res2["ok"])
        self.assertEqual(self.git(self.origin, "rev-list", "--count", f"{self.base}..main"), "1")
        # A dry run never writes onto an already published candidate.
        head, res3 = ac.dry_run_commit(str(self.repo), sha, "origin/main", "origin", "archive/test", "m")
        self.assertIsNone(head)
        self.assertTrue(res3["already_published"])

    def test_already_published_candidate_with_extra_paths_is_rejected(self):
        sha = self.week_pub()
        ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "m", "archive/test")
        self.git(self.repo, "fetch", "-q", "origin")
        evil = self.candidate(self.week_files(), self.request("reports/2026-27/2026-W50", mode="publish"),
                              branch="archive/evil", extra={"scripts/x.py": "x"})
        res = self.validate(evil)
        self.assertRejected(res, "Unexpected change outside the archive folder")
        self.assertNotIn("already_published", res)

    def test_rejected_publication_never_carries_metadata(self):
        sha = self.week_pub()
        commit, res = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "m", "archive/test", lambda a, b: False)
        self.assertIsNone(commit)
        self.assertIsNone(res["metadata"])
        self.assertEqual(res["sha256"], {})
        self.git(self.repo, "push", "-q", "-f", "origin", f"{self.base}:refs/heads/archive/test")
        commit, res = ac.publish(str(self.repo), sha, "origin/main", "origin", "main", 3, "m", "archive/test")
        self.assertIsNone(commit)
        self.assertRejected(res, "candidate branch no longer points")
        self.assertIsNone(res["metadata"])
        self.assertEqual(res["sha256"], {})

    def test_workflow_reports_already_published_and_skips_the_rest(self):
        text = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "archive-publish.yml").read_text()
        step = text.split("- name: Report an archive that is already published")[1].split("- name:")[0]
        self.assertIn("steps.validate.outputs.already == 'true'", step)
        self.assertIn("steps.validate.outputs.mode != 'publish' || env.ARCHIVE_PUBLISH != 'true'", step)
        self.assertIn("already published at main commit", step)
        dry = text.split("- name: Dry run, commit")[1].split("- name:")[0]
        self.assertIn("steps.validate.outputs.already != 'true'", dry)

    def test_different_existing_folder_is_not_reported_as_published(self):
        sha = self.week_pub()
        other = self.tmp / "other"
        self.git(self.tmp, "clone", "-q", str(self.origin), str(other))
        for rel, c in self.week_files().items():
            p = other / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(c + "different")
        self.git(other, "add", "-A")
        self.git(other, "commit", "-q", "-m", "other")
        self.git(other, "push", "-q", "origin", "main")
        self.git(self.repo, "fetch", "-q", "origin")
        res = self.validate(sha)
        self.assertRejected(res, "already exists")
        self.assertNotIn("already_published", res)

    def test_cli_publish_prints_commit_and_writes_result(self):
        sha = self.week_pub()
        out = self.tmp / "pub"
        buf = io.StringIO()
        with redirect_stdout(buf), mock.patch.object(ac, "gh_pr_check", lambda *a: (lambda sha, br: True)):
            rc = ac.main(["publish", "--repo", str(self.repo), "--candidate-sha", sha, "--branch", "main",
                          "--message", "Publish archive", "--candidate-branch", "archive/test", "--pr", "7",
                          "--github-repo", "o/r", "--out-dir", str(out)])
        self.assertEqual(rc, 0)
        commit = buf.getvalue().strip()
        self.assertEqual(commit, self.git(self.origin, "rev-parse", "main"))
        self.assertEqual(json.loads((out / "result.json").read_text())["main_commit"], commit)

    def test_dry_run_commit_adds_only_metadata_on_candidate_branch(self):
        sha = self.week_ok()
        self.git(self.repo, "push", "-q", "origin", f"{sha}:refs/heads/archive/test")
        head, res = ac.dry_run_commit(str(self.repo), sha, "origin/main", "origin", "archive/test", "Computed metadata")
        self.assertTrue(res["ok"])
        self.assertEqual(self.git(self.origin, "rev-parse", "archive/test"), head)
        self.assertEqual(self.git(self.origin, "rev-parse", f"{head}^"), sha)
        self.assertEqual(self.git(self.origin, "diff", "--name-status", sha, head), "A\treports/2026-27/2026-W50/metadata.json")
        self.assertEqual(self.git(self.origin, "show", f"{head}:reports/2026-27/2026-W50/metadata.json") + "\n", res["metadata"])
        self.assertEqual(self.git(self.origin, "rev-parse", "main"), self.base)

    def test_dry_run_commit_refuses_when_branch_moved(self):
        sha = self.week_ok()
        self.git(self.repo, "push", "-q", "origin", f"{sha}:refs/heads/archive/test")
        other = self.tmp / "other"
        self.git(self.tmp, "clone", "-q", "-b", "archive/test", str(self.origin), str(other))
        (other / "more.txt").write_text("m")
        self.git(other, "add", "-A")
        self.git(other, "commit", "-q", "-m", "author pushed")
        self.git(other, "push", "-q", "origin", "archive/test")
        moved = self.git(other, "rev-parse", "HEAD")
        with self.assertRaises(ac.Internal):
            ac.dry_run_commit(str(self.repo), sha, "origin/main", "origin", "archive/test", "m")
        self.assertEqual(self.git(self.origin, "rev-parse", "archive/test"), moved)

    def test_candidate_with_dry_run_metadata_must_delete_it_before_resubmitting(self):
        sha = self.week_ok()
        self.git(self.repo, "push", "-q", "origin", f"{sha}:refs/heads/archive/test")
        head, _ = ac.dry_run_commit(str(self.repo), sha, "origin/main", "origin", "archive/test", "m")
        self.assertRejected(self.validate(head), "Unexpected change")
        fixed = self.candidate({"reports/2026-27/2026-W50/metadata.json": None}, self.request("reports/2026-27/2026-W50", mode="publish"),
                               branch="archive/fixed", base=head, extra=None)
        self.assertTrue(self.validate(fixed)["ok"])

    def test_cli_rejects_bad_branch_and_remote(self):
        for bad in ("--branch", "../x"), ("--branch", "-x"), ("--remote", "a b"):
            with self.subTest(bad), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                ac.main(["publish", "--candidate-sha", self.base, "--candidate-branch", "archive/test", "--branch", "main", *bad] if bad[0] == "--remote"
                        else ["publish", "--candidate-sha", self.base, "--candidate-branch", "archive/test", bad[0], bad[1]])


if __name__ == "__main__":
    unittest.main()
