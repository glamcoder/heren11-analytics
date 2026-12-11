"""Tests for scripts/publish_recording.sh using local bare/clone repositories. No network.

Validation and regeneration are stubbed through the documented env overrides; the stubs are pure
functions of the tracked inputs, like the real analytics.
"""
import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "publish_recording.sh"
EXPORT = "recordings/matches/2026-2027/2017335"
SEASON = "2026-2027"
# Stub of analyze_recordings --check: fails for a literal INVALID marker or when data/flag exists.
CHECK = '! grep -q INVALID "$1/manifest.json" && [ ! -e data/flag ]'
# Stub regeneration: a pure function of the tracked inputs. A match is "pending_review" when
# data/hold exists or its manifest says HOLD, otherwise "verified".
REGEN = r'''mkdir -p data/analytics/video && cat recordings/matches/*/*/rallies.csv > data/analytics/video/all.txt \
&& echo "$STUB_NOW" > data/readiness.json \
&& python3 -c "
import glob, json, os
ms = []
for f in sorted(glob.glob('recordings/matches/*/*/manifest.json')):
    raw = open(f).read()
    ms.append({'match_id': json.loads(raw)['nevobo_match_id'],
               'state': 'pending_review' if ('HOLD' in raw or os.path.exists('data/hold')) else 'verified'})
json.dump({'matches': ms}, open('data/analytics/video/reconciliation.json', 'w'))
"'''


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def manifest(mid, rallies="new\n", observations="[]\n", **over):
    meta = {"nevobo_match_id": mid, "season": SEASON, "status": "finalized", "approved_for_publication": True,
            "sha256": {"rallies.csv": sha(rallies), "observations.json": sha(observations)}}
    meta.update(over)
    return json.dumps(meta, sort_keys=True)


class PublishRecordingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e", GIT_COMMITTER_NAME="t",
                        GIT_COMMITTER_EMAIL="t@e", GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="commit.gpgsign",
                        GIT_CONFIG_VALUE_0="false", STUB_NOW="t1", PUBLISH_RECORDING_CHECK_CMD=CHECK,
                        PUBLISH_RECORDING_REGEN_CMD=REGEN)
        self.origin = self.tmp / "origin.git"
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin))
        seed = self.clone("seed")
        self.export(seed, "2017000", rallies="old\n")
        self.write(seed, "data/authoring/README.md", "tracked so the data/authoring pathspec always matches\n")
        self.git(seed, "add", "-A")
        self.git(seed, "commit", "-q", "-m", "seed")
        self.git(seed, "push", "-q", "origin", "HEAD:main")
        self.runner = self.clone("runner")
        self.other = self.clone("other")

    def git(self, cwd, *args):
        return subprocess.run(["git", *args], cwd=cwd, env=self.env, check=True, capture_output=True, text=True).stdout

    def clone(self, name):
        path = self.tmp / name
        self.git(self.tmp, "clone", "-q", str(self.origin), str(path))
        self.git(path, "checkout", "-q", "-B", "main")
        return path

    @staticmethod
    def write(root, rel, text):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def export(self, root, mid, rallies="new\n", observations="[]\n", report=None, **over):
        base = f"recordings/matches/{SEASON}/{mid}"
        self.write(root, f"{base}/manifest.json", manifest(mid, rallies, observations, **over))
        self.write(root, f"{base}/rallies.csv", rallies)
        self.write(root, f"{base}/observations.json", observations)
        if report is not None:
            self.write(root, f"{base}/report.md", report)

    def stage_export(self, root=None, **kw):
        self.export(root or self.runner, "2017335", **kw)

    def run_tool(self, *args, root=None, denylist=False, **env):
        flag = [] if denylist else ["--no-denylist-ok"]
        return subprocess.run(["bash", str(SCRIPT), *flag, *args], cwd=root or self.runner,
                              env=dict(self.env, **env), capture_output=True, text=True)

    def origin_head(self):
        return self.git(self.origin, "rev-parse", "main").strip()

    def origin_show(self, rel):
        return self.git(self.origin, "show", f"main:{rel}")

    def origin_files(self, rev):
        return set(self.git(self.origin, "diff-tree", "--no-commit-id", "--name-only", "-r", rev).split())

    def test_success_is_one_commit_with_export_and_outputs(self):
        before = self.origin_head()
        self.stage_export()
        result = self.run_tool(EXPORT)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git(self.origin, "rev-list", "--count", f"{before}..main").strip(), "1")
        self.assertEqual(self.origin_files("main"), {
            f"{EXPORT}/manifest.json", f"{EXPORT}/rallies.csv", f"{EXPORT}/observations.json",
            "data/analytics/video/all.txt", "data/analytics/video/reconciliation.json", "data/readiness.json"})
        self.assertEqual(self.origin_show("data/analytics/video/all.txt"), "old\nnew\n")

    def test_correct_v1_export_after_player_evidence_is_released(self):
        directory = f"recordings/player-evidence/{SEASON}/2017000"
        for name in ("player-actions.json", "anchors.json"):
            self.write(self.runner, f"{directory}/{name}", "{}")
        self.git(self.runner, "add", directory)
        self.git(self.runner, "commit", "-q", "-m", "player evidence")
        self.git(self.runner, "push", "-q", "origin", "HEAD:main")
        self.export(self.runner, "2017000", rallies="corrected\n")
        result = self.run_tool(f"recordings/matches/{SEASON}/2017000")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.origin_show(f"recordings/matches/{SEASON}/2017000/rallies.csv"), "corrected\n")
        self.assertFalse(any(path.startswith(directory + "/") for path in self.origin_files("main")))

    def test_validation_failure_commits_and_pushes_nothing(self):
        before = self.origin_head()
        local_before = self.git(self.runner, "rev-parse", "HEAD")
        self.stage_export(note="INVALID")
        result = self.run_tool(EXPORT)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("validation failed", result.stderr)
        self.assertEqual(self.origin_head(), before)
        self.assertEqual(self.git(self.runner, "rev-parse", "HEAD"), local_before)
        self.assertEqual(sorted(q.name for q in (self.runner / "data").iterdir()), ["authoring"])  # nothing regenerated either

    def test_regeneration_failure_publishes_nothing(self):
        before = self.origin_head()
        self.stage_export()
        result = self.run_tool(EXPORT, PUBLISH_RECORDING_REGEN_CMD="exit 5")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.origin_head(), before)

    def test_disallowed_paths_are_refused(self):
        before = self.origin_head()
        self.stage_export()
        self.write(self.runner, "recordings/video/2017335/clip.mp4", "x")
        self.write(self.runner, "scripts/evil.sh", "x")
        for bad in ("recordings/video/2017335", "recordings/work/x", ".private/x", "scripts/evil.sh",
                    f"{EXPORT}/clip.mp4", f"{EXPORT}/../../../scripts/evil.sh", "/etc/passwd", "recordings/matches/2026-2027"):
            with self.subTest(path=bad):
                result = self.run_tool(bad)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("refused", result.stderr)
        self.assertEqual(self.origin_head(), before)

    def test_unrelated_tracked_change_is_refused(self):
        self.stage_export()
        (self.runner / "README.md").write_text("x")
        self.git(self.runner, "add", "README.md")
        self.git(self.runner, "commit", "-q", "-m", "local")
        result = self.run_tool(EXPORT)
        self.assertEqual(result.returncode, 1)
        self.assertIn("pull first", result.stderr)

    def test_staged_index_is_refused(self):
        self.stage_export()
        self.write(self.runner, "scripts/other.txt", "x")
        self.git(self.runner, "add", "scripts/other.txt")
        result = self.run_tool(EXPORT)
        self.assertEqual(result.returncode, 1)
        self.assertIn("index is not empty", result.stderr)

    def test_dry_run_commits_nothing_and_lists_files(self):
        before = self.origin_head()
        local_before = self.git(self.runner, "rev-parse", "HEAD")
        self.stage_export()
        result = self.run_tool("--dry-run", EXPORT)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("dry run", result.stdout)
        self.assertIn(f"{EXPORT}/manifest.json", result.stdout)
        self.assertIn("data/readiness.json", result.stdout)
        self.assertEqual(self.origin_head(), before)
        self.assertEqual(self.git(self.runner, "rev-parse", "HEAD"), local_before)
        self.assertEqual(self.git(self.runner, "diff", "--cached", "--name-only"), "")

    def late_writer(self, late_cmd, regen=REGEN):
        """A regen command that, once, lets a concurrent writer push after the tool's tip check."""
        late = self.tmp / "late.sh"
        marker = self.tmp / "raced"
        late.write_text(
            "#!/usr/bin/env bash\nset -e\n"
            f'if [ ! -f "{marker}" ]; then touch "{marker}"; cd "{self.other}"; '
            f"{late_cmd} git add -A; git commit -q -m late; git push -q origin HEAD:main; cd \"$OLDPWD\"; fi\n"
            f"{regen}\n")
        return f'bash "{late}"'

    def late_export(self):
        d = f"recordings/matches/{SEASON}/2017002"
        return (f"mkdir -p {d}; echo late > {d}/rallies.csv; echo '[]' > {d}/observations.json; "
                f"echo '{manifest('2017002', 'late' + chr(10), '[]' + chr(10))}' > {d}/manifest.json; ")

    OUTPUTS = {"data/analytics/video/all.txt", "data/analytics/video/reconciliation.json", "data/readiness.json"}
    FILES = {f"{EXPORT}/manifest.json", f"{EXPORT}/rallies.csv", f"{EXPORT}/observations.json"}

    def test_push_conflict_recomputes_into_a_single_commit(self):
        self.stage_export()
        tip = self.origin_head()
        result = self.run_tool(EXPORT, PUBLISH_RECORDING_REGEN_CMD=self.late_writer(self.late_export()))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("recomputing", result.stderr)
        self.git(self.origin, "merge-base", "--is-ancestor", tip, "main")
        self.assertEqual(self.git(self.origin, "rev-list", "--count", f"{tip}..main").strip(), "2")  # late writer + ours
        self.assertEqual(self.origin_show(f"{EXPORT}/rallies.csv"), "new\n")
        # Recomputed on the merged inputs: old, late, new (sorted by path).
        self.assertEqual(self.origin_show("data/analytics/video/all.txt"), "old\nlate\nnew\n")
        self.assertEqual(self.origin_files("main"), self.FILES | self.OUTPUTS)

    # Finding 1: only the selected export may differ from HEAD.
    def test_unselected_edits_are_refused(self):
        self.stage_export()
        other = "recordings/matches/2026-2027/2017000/rallies.csv"
        cases = {
            "tracked edit of another match": lambda: self.write(self.runner, other, "edited\n"),
            "untracked other export": lambda: self.export(self.runner, "2017777"),
            "edit under data": lambda: self.write(self.runner, "data/normalized.json", "{}"),
            "stray untracked output": lambda: self.write(self.runner, "data/analytics/video/stray.txt", "x"),
        }
        for name, make in cases.items():
            with self.subTest(name):
                self.git(self.runner, "checkout", "-q", "--", ".")
                self.git(self.runner, "clean", "-qfd", "--", "data", "recordings/matches/2026-2027/2017777")
                self.stage_export()
                make()
                before = self.origin_head()
                result = self.run_tool(EXPORT)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("outside the selected export", result.stderr)
                self.assertEqual(self.origin_head(), before)

    def test_unselected_staged_edit_is_refused(self):
        self.stage_export()
        self.write(self.runner, "recordings/matches/2026-2027/2017000/rallies.csv", "edited\n")
        self.git(self.runner, "add", "recordings/matches/2026-2027/2017000/rallies.csv")
        result = self.run_tool(EXPORT)
        self.assertEqual(result.returncode, 1)
        self.assertIn("index is not empty", result.stderr)

    # Finding 2: human approval, exact file set, hashes.
    def test_unapproved_or_malformed_exports_are_refused(self):
        def tamper(path, text):
            return lambda: self.write(self.runner, f"{EXPORT}/{path}", text)
        cases = {
            "not approved": dict(approved_for_publication=False),
            "approval is a string": dict(approved_for_publication="true"),
            "approval missing": dict(approved_for_publication=None),
            "draft status": dict(status="draft"),
            "wrong match id": dict(nevobo_match_id="999"),
        }
        for name, over in cases.items():
            with self.subTest(name):
                self.stage_export(**over)
                if name == "approval missing":
                    meta = json.loads((self.runner / EXPORT / "manifest.json").read_text())
                    del meta["approved_for_publication"]
                    (self.runner / EXPORT / "manifest.json").write_text(json.dumps(meta))
                before = self.origin_head()
                result = self.run_tool(EXPORT)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("refused", result.stderr)
                self.assertEqual(self.origin_head(), before)
        extra = {
            "extra file": lambda: self.write(self.runner, f"{EXPORT}/clip.mp4", "x"),
            "missing observations": lambda: (self.runner / EXPORT / "observations.json").unlink(),
            "rallies hash mismatch": tamper("rallies.csv", "tampered\n"),
            "observations hash mismatch": tamper("observations.json", "[1]\n"),
        }
        for name, make in extra.items():
            with self.subTest(name):
                self.stage_export()
                make()
                before = self.origin_head()
                result = self.run_tool(EXPORT)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("refused", result.stderr)
                self.assertEqual(self.origin_head(), before)

    def test_check_command_nonzero_refuses(self):
        self.stage_export()
        result = self.run_tool(EXPORT, PUBLISH_RECORDING_CHECK_CMD="exit 3")
        self.assertEqual(result.returncode, 1)
        self.assertIn("validation failed", result.stderr)

    def test_held_match_after_regeneration_is_refused(self):
        before = self.origin_head()
        self.stage_export(note="HOLD")
        result = self.run_tool(EXPORT)
        self.assertEqual(result.returncode, 1)
        self.assertIn("not 'verified'", result.stderr)
        self.assertEqual(self.origin_head(), before)

    # Finding 3: every retry re-validates against the new source revision.
    def test_retry_revalidates_check_against_new_tip(self):
        self.stage_export()
        tip = self.origin_head()
        late = self.late_writer("mkdir -p data; echo x > data/flag; ")  # makes the stub --check fail
        result = self.run_tool(EXPORT, PUBLISH_RECORDING_REGEN_CMD=late)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("recomputing", result.stderr)
        self.assertIn("validation failed", result.stderr)
        self.assertEqual(self.git(self.origin, "rev-list", "--count", f"{tip}..main").strip(), "1")  # late writer only
        self.assertFalse(self.git(self.origin, "ls-tree", "-r", "--name-only", "main").count(EXPORT))

    def test_retry_revalidates_reconciliation_against_new_tip(self):
        self.stage_export()
        late = self.late_writer("mkdir -p data; echo x > data/hold; ")  # new source revision holds the match
        result = self.run_tool(EXPORT, PUBLISH_RECORDING_REGEN_CMD=late)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("not 'verified'", result.stderr)
        self.assertNotIn(EXPORT, self.git(self.origin, "ls-tree", "-r", "--name-only", "main"))

    def test_retry_revalidates_approval_on_new_tip(self):
        # Only report.md differs in our selection; the new tip withdraws approval in the manifest.
        self.seed_with_report()
        self.write(self.runner, f"{EXPORT}/report.md", "edited report\n")
        withdrawn = manifest("2017335", approved_for_publication=False)
        late_cmd = f"echo '{withdrawn}' > {EXPORT}/manifest.json; "
        before = self.origin_head()
        result = self.run_tool(EXPORT, PUBLISH_RECORDING_REGEN_CMD=self.late_writer(late_cmd))
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("recomputing", result.stderr)
        self.assertIn("approved_for_publication", result.stderr)
        self.assertEqual(self.git(self.origin, "rev-list", "--count", f"{before}..main").strip(), "1")
        self.assertEqual(self.origin_show(f"{EXPORT}/report.md"), "old report\n")

    def seed_with_report(self):
        self.stage_export(root=self.other, report="old report\n")
        self.git(self.other, "add", "-A")
        self.git(self.other, "commit", "-q", "-m", "with report")
        self.git(self.other, "push", "-q", "origin", "HEAD:main")
        self.git(self.runner, "pull", "-q", "origin", "main")

    # Finding 4: the published directory equals the selected export, deletions included.
    def test_removed_report_is_removed_from_published_directory(self):
        self.seed_with_report()
        (self.runner / EXPORT / "report.md").unlink()
        self.export(self.runner, "2017335", rallies="new2\n")
        result = self.run_tool(EXPORT)
        self.assertEqual(result.returncode, 0, result.stderr)
        listing = self.git(self.origin, "ls-tree", "-r", "--name-only", "main", EXPORT).split()
        self.assertEqual(set(listing), self.FILES)
        self.assertEqual(self.origin_show(f"{EXPORT}/rallies.csv"), "new2\n")

    def test_removed_report_stays_removed_across_a_conflict_retry(self):
        self.seed_with_report()
        (self.runner / EXPORT / "report.md").unlink()
        result = self.run_tool(EXPORT, PUBLISH_RECORDING_REGEN_CMD=self.late_writer(self.late_export()))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("recomputing", result.stderr)
        listing = self.git(self.origin, "ls-tree", "-r", "--name-only", "main", EXPORT).split()
        self.assertEqual(set(listing), self.FILES)

    # Finding 5: only generated outputs and the selection are staged.
    def test_files_regeneration_did_not_produce_are_not_staged(self):
        self.stage_export()
        regen = REGEN + "; echo junk > data/other.json; mkdir -p scripts; echo junk > scripts/junk.sh"
        result = self.run_tool(EXPORT, PUBLISH_RECORDING_REGEN_CMD=regen)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.origin_files("main"), self.FILES | self.OUTPUTS)
        self.assertEqual(self.git(self.runner, "diff", "--cached", "--name-only"), "")

    def test_authoring_bundle_is_committed_with_the_publication(self):
        self.stage_export()
        regen = REGEN + "; mkdir -p data/authoring/2026-27 && echo bundle > data/authoring/2026-27/2026-W50.json"
        result = self.run_tool(EXPORT, PUBLISH_RECORDING_REGEN_CMD=regen)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.origin_files("main"), self.FILES | self.OUTPUTS | {"data/authoring/2026-27/2026-W50.json"})

    def test_bundle_first_generated_on_a_conflict_retry_is_committed(self):
        self.stage_export()
        regen = REGEN + "; if grep -q late data/analytics/video/all.txt; then echo bundle > data/authoring/b.json; fi"
        result = self.run_tool(EXPORT, PUBLISH_RECORDING_REGEN_CMD=self.late_writer(self.late_export(), regen=regen))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("recomputing", result.stderr)
        self.assertIn("data/authoring/b.json", self.origin_files("main"))

    def test_dry_run_lists_exactly_selection_and_outputs(self):
        self.stage_export()
        result = self.run_tool("--dry-run", EXPORT)
        self.assertEqual(result.returncode, 0, result.stderr)
        listed = {line.strip() for line in result.stdout.splitlines()[1:]}
        self.assertEqual(listed, self.FILES | self.OUTPUTS)

    def test_ignored_unselected_export_is_refused(self):
        before = self.origin_head()
        self.stage_export()
        self.write(self.runner, ".git/info/exclude", "recordings/matches/2026-2027/2017999/\n")
        self.export(self.runner, "2017999", rallies="ghost\n")
        result = self.run_tool(EXPORT)
        self.assertEqual(result.returncode, 1)
        self.assertIn("ignored file outside the selected", result.stderr)
        self.assertEqual(self.origin_head(), before)
        self.assertEqual(sorted(q.name for q in (self.runner / "data").iterdir()), ["authoring"])

    def test_staged_bytes_must_match_manifest_hashes(self):
        # CRLF rallies.csv hashes fine on disk, but autocrlf normalizes the staged blob to LF.
        before = self.origin_head()
        self.git(self.runner, "config", "core.autocrlf", "true")
        self.stage_export(rallies="a\r\nb\r\n")
        result = self.run_tool(EXPORT)
        self.assertEqual(result.returncode, 1)
        self.assertIn("rallies.csv sha256 does not match the manifest", result.stderr)
        self.assertEqual(self.origin_head(), before)
        self.assertEqual(self.git(self.runner, "diff", "--cached", "--name-only"), "")

    def test_ignored_file_inside_selection_is_not_silently_omitted(self):
        before = self.origin_head()
        self.stage_export(report="r\n")
        self.write(self.runner, ".git/info/exclude", "report.md\n")
        result = self.run_tool(EXPORT)
        self.assertEqual(result.returncode, 1)
        self.assertIn("staged files differ from the directory", result.stderr)
        self.assertEqual(self.origin_head(), before)

    def test_privacy_denylist_hit_in_optional_report_is_refused(self):
        before = self.origin_head()
        self.write(self.runner, ".private/denylist.txt", "zorgonmarker\n")
        self.stage_export(report="mentions zorgonmarker here\n")
        result = self.run_tool(EXPORT, denylist=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("privacy scan failed", result.stderr)
        self.assertEqual(self.origin_head(), before)

    def test_missing_denylist_refuses_unless_flag_given(self):
        before = self.origin_head()
        self.stage_export()
        result = self.run_tool(EXPORT, denylist=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("denylist not found", result.stderr)
        self.assertEqual(self.origin_head(), before)
        self.git(self.runner, "clean", "-fdq", "data")  # drop the refused run's regenerated outputs
        self.assertEqual(self.run_tool(EXPORT).returncode, 0)

    def test_clean_denylist_present_publishes(self):
        self.write(self.runner, ".private/denylist.txt", "zorgonmarker\n")
        self.stage_export()
        result = self.run_tool(EXPORT, denylist=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
