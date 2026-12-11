"""Tests for scripts/publish_recording.sh using local bare/clone repositories. No network.

Validation and regeneration are stubbed through the documented env overrides; the stubs are pure
functions of the tracked inputs, like the real analytics.
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "publish_recording.sh"
EXPORT = "recordings/matches/2026-2027/2017335"
CHECK = '[ "$(cat "$1/manifest.json")" != INVALID ]'
REGEN = ('mkdir -p data/analytics/video && cat recordings/matches/*/*/rallies.csv > data/analytics/video/all.txt '
         '&& echo "$STUB_NOW" > data/readiness.json')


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
        self.write(seed, "recordings/matches/2026-2027/2017000/manifest.json", "{}")
        self.write(seed, "recordings/matches/2026-2027/2017000/rallies.csv", "old\n")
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

    def stage_export(self, root=None, manifest="{}"):
        root = root or self.runner
        self.write(root, f"{EXPORT}/manifest.json", manifest)
        self.write(root, f"{EXPORT}/rallies.csv", "new\n")

    def run_tool(self, *args, root=None, **env):
        return subprocess.run(["bash", str(SCRIPT), *args], cwd=root or self.runner,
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
            f"{EXPORT}/manifest.json", f"{EXPORT}/rallies.csv", "data/analytics/video/all.txt", "data/readiness.json"})
        self.assertEqual(self.origin_show("data/analytics/video/all.txt"), "old\nnew\n")

    def test_validation_failure_commits_and_pushes_nothing(self):
        before = self.origin_head()
        local_before = self.git(self.runner, "rev-parse", "HEAD")
        self.stage_export(manifest="INVALID")
        result = self.run_tool(EXPORT)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("validation failed", result.stderr)
        self.assertEqual(self.origin_head(), before)
        self.assertEqual(self.git(self.runner, "rev-parse", "HEAD"), local_before)
        self.assertFalse((self.runner / "data").exists())  # nothing regenerated either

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
        self.write(self.runner, "recordings/matches/2026-2027/2017000/rallies.csv", "old\n")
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

    def test_push_conflict_recomputes_into_a_single_commit(self):
        self.stage_export()
        # A concurrent writer lands a commit during regeneration, after the tool's tip check.
        late = self.tmp / "late.sh"
        marker = self.tmp / "raced"
        late.write_text(
            "#!/usr/bin/env bash\nset -e\n"
            f'if [ ! -f "{marker}" ]; then touch "{marker}"; cd "{self.other}"; '
            "mkdir -p recordings/matches/2026-2027/2017002; "
            "echo late > recordings/matches/2026-2027/2017002/rallies.csv; "
            "echo '{}' > recordings/matches/2026-2027/2017002/manifest.json; "
            "git add -A; git commit -q -m late; git push -q origin HEAD:main; cd \"$OLDPWD\"; fi\n"
            f"{REGEN}\n")
        tip = self.origin_head()
        result = self.run_tool(EXPORT, PUBLISH_RECORDING_REGEN_CMD=f'bash "{late}"')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("recomputing", result.stderr)
        self.git(self.origin, "merge-base", "--is-ancestor", tip, "main")
        self.assertEqual(self.git(self.origin, "rev-list", "--count", f"{tip}..main").strip(), "2")  # late writer + ours
        self.assertEqual(self.origin_show(f"{EXPORT}/rallies.csv"), "new\n")
        # Recomputed on the merged inputs: old, late, new (sorted by path).
        self.assertEqual(self.origin_show("data/analytics/video/all.txt"), "old\nlate\nnew\n")
        self.assertEqual(self.origin_files("main"), {
            f"{EXPORT}/manifest.json", f"{EXPORT}/rallies.csv", "data/analytics/video/all.txt", "data/readiness.json"})


if __name__ == "__main__":
    unittest.main()
