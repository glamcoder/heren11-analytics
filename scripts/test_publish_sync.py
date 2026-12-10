"""Fault-injection tests for scripts/publish_sync.sh using local bare/clone repositories. No network."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "publish_sync.sh"
# Stub for the real analysis: outputs are a pure function of the inputs; readiness carries a "clock".
RECOMPUTE = 'cat raw/*.txt other/*.txt > data/out.txt && echo "$STUB_NOW" > data/readiness.txt'


class PublishSyncTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e", GIT_COMMITTER_NAME="t",
                        GIT_COMMITTER_EMAIL="t@e", STUB_NOW="t1")
        self.origin = self.tmp / "origin.git"
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin))
        seed = self.clone("seed")
        for rel, text in {"raw/a.txt": "a1\n", "other/o.txt": "o1\n"}.items():
            self.write(seed, rel, text)
        (seed / "data").mkdir()
        self.recompute(seed)
        self.git(seed, "add", "-A")
        self.git(seed, "commit", "-q", "-m", "seed")
        self.git(seed, "push", "-q", "origin", "HEAD:main")
        self.runner = self.clone("runner")
        self.other = self.clone("other")

    def git(self, cwd, *args, check=True):
        run = subprocess.run(["git", *args], cwd=cwd, env=self.env, check=check, capture_output=True, text=True)
        return run.stdout if check else str(run.returncode)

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

    def recompute(self, root, now=None):
        env = dict(self.env, STUB_NOW=now or self.env["STUB_NOW"])
        subprocess.run(["bash", "-c", RECOMPUTE], cwd=root, env=env, check=True)

    def publish(self, root, recompute=RECOMPUTE, fetched=("raw/a.txt",), **extra):
        manifest = self.tmp / "fetched-files.txt"
        manifest.write_text("".join(p + "\n" for p in fetched))
        env = dict(self.env, PUBLISH_MESSAGE="Sync", PUBLISH_ADD_PATHS="raw data other",
                   PUBLISH_INPUT_MANIFEST=str(manifest), PUBLISH_RECOMPUTE_CMD=recompute, **extra)
        return subprocess.run(["bash", str(SCRIPT)], cwd=root, env=env, capture_output=True, text=True)

    def origin_show(self, rel):
        return self.git(self.origin, "show", f"main:{rel}")

    def origin_head(self):
        return self.git(self.origin, "rev-parse", "main").strip()

    def stage_run(self, raw="a2\n"):
        """What the workflow does before publishing: new fetched input, recomputed outputs."""
        self.write(self.runner, "raw/a.txt", raw)
        self.recompute(self.runner)

    def test_clean_publish_is_one_commit_with_inputs_and_outputs(self):
        before = self.origin_head()
        self.stage_run()
        result = self.publish(self.runner)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git(self.origin, "rev-list", "--count", f"{before}..main").strip(), "1")
        self.assertEqual(self.origin_show("raw/a.txt"), "a2\n")
        self.assertEqual(self.origin_show("data/out.txt"), "a2\no1\n")

    def test_partial_failure_publishes_nothing(self):
        # Workflow semantics: steps run under `bash -e`; a failing analysis step never reaches publish.
        before = self.origin_head()
        self.write(self.runner, "raw/a.txt", "a2\n")
        pipeline = f'set -e; false; bash "{SCRIPT}"'
        env = dict(self.env, PUBLISH_MESSAGE="Sync", PUBLISH_ADD_PATHS="raw data", PUBLISH_RECOMPUTE_CMD=RECOMPUTE)
        run = subprocess.run(["bash", "-c", pipeline], cwd=self.runner, env=env, capture_output=True, text=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(self.origin_head(), before)

    def test_recompute_failure_after_conflict_leaves_origin_with_only_other_writer(self):
        self.stage_run()
        self.write(self.other, "other/x.txt", "x1\n")
        self.git(self.other, "add", "-A")
        self.git(self.other, "commit", "-q", "-m", "other writer")
        self.git(self.other, "push", "-q", "origin", "HEAD:main")
        other_head = self.origin_head()
        result = self.publish(self.runner, recompute="exit 7")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.origin_head(), other_head)
        self.assertEqual(self.origin_show("raw/a.txt"), "a1\n")  # no mixed state published

    def test_concurrent_update_recomputes_on_new_base_without_force(self):
        self.stage_run()
        self.write(self.other, "other/x.txt", "x1\n")
        self.write(self.other, "data/out.txt", "STALE GENERATED FILE FROM OTHER WRITER\n")
        self.git(self.other, "add", "-A")
        self.git(self.other, "commit", "-q", "-m", "other writer")
        self.git(self.other, "push", "-q", "origin", "HEAD:main")
        other_head = self.origin_head()
        result = self.publish(self.runner)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("recomputing", result.stderr)
        # The other writer's commit is an ancestor: history was extended, never rewritten.
        self.git(self.origin, "merge-base", "--is-ancestor", other_head, "main")
        self.assertEqual(self.origin_show("other/x.txt"), "x1\n")
        self.assertEqual(self.origin_show("raw/a.txt"), "a2\n")  # fetched input not lost
        # Output is consistent with the merged inputs, not a rebase of the stale generated file.
        self.assertEqual(self.origin_show("data/out.txt"), "a2\no1\nx1\n")
        self.assertEqual(self.git(self.origin, "rev-list", "--count", f"{other_head}..main").strip(), "1")

    def push_other(self, rel, text):
        self.write(self.other, rel, text)
        self.git(self.other, "add", "-A")
        self.git(self.other, "commit", "-q", "-m", "other writer")
        self.git(self.other, "push", "-q", "origin", "HEAD:main")

    def test_unrefreshed_cached_file_does_not_overwrite_concurrent_newer_evidence(self):
        self.stage_run()  # other/o.txt is in the manifest but this run left it unchanged (failed refresh)
        self.push_other("other/o.txt", "o2-newer\n")
        result = self.publish(self.runner, fetched=("raw/a.txt", "other/o.txt"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.origin_show("other/o.txt"), "o2-newer\n")
        self.assertEqual(self.origin_show("data/out.txt"), "a2\no2-newer\n")

    def test_file_changed_by_both_sides_is_a_conflict_and_publishes_nothing(self):
        self.stage_run()
        self.write(self.runner, "other/o.txt", "o-ours\n")
        self.push_other("other/o.txt", "o-theirs\n")
        other_head = self.origin_head()
        result = self.publish(self.runner, fetched=("raw/a.txt", "other/o.txt"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("conflict", result.stderr)
        self.assertEqual(self.origin_head(), other_head)

    def test_files_outside_the_manifest_are_not_restored(self):
        self.stage_run()
        self.write(self.runner, "other/o.txt", "o-ours\n")  # changed but not declared as fetched
        self.push_other("other/x.txt", "x1\n")
        result = self.publish(self.runner)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.origin_show("other/o.txt"), "o1\n")

    def test_commit_from_another_branch_is_never_pushed_to_main(self):
        self.git(self.runner, "checkout", "-q", "-b", "feature")
        self.write(self.runner, "feature.txt", "unreviewed\n")
        self.git(self.runner, "add", "-A")
        self.git(self.runner, "commit", "-q", "-m", "feature work")
        feature_sha = self.git(self.runner, "rev-parse", "HEAD").strip()
        self.stage_run()
        result = self.publish(self.runner)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(self.git(self.origin, "merge-base", "--is-ancestor", feature_sha, "main", check=False), "")
        self.assertEqual(self.git(self.origin, "ls-tree", "-r", "--name-only", "main").count("feature.txt"), 0)
        self.assertEqual(self.origin_show("raw/a.txt"), "a2\n")

    def push_other_delete(self, rel, keep="other/x.txt"):
        (self.other / rel).unlink()
        self.write(self.other, keep, "x1\n")
        self.git(self.other, "add", "-A")
        self.git(self.other, "commit", "-q", "-m", "other writer deletes")
        self.git(self.other, "push", "-q", "origin", "HEAD:main")

    def test_concurrent_deletion_of_unchanged_file_is_kept(self):
        self.stage_run()
        self.push_other_delete("other/o.txt")
        result = self.publish(self.runner, fetched=("raw/a.txt", "other/o.txt"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("other/o.txt", self.git(self.origin, "ls-tree", "-r", "--name-only", "main"))
        self.assertEqual(self.origin_show("data/out.txt"), "a2\nx1\n")

    def test_concurrent_deletion_of_file_we_modified_is_a_conflict(self):
        self.stage_run()
        self.write(self.runner, "other/o.txt", "o-ours\n")
        self.push_other_delete("other/o.txt")
        other_head = self.origin_head()
        result = self.publish(self.runner, fetched=("raw/a.txt", "other/o.txt"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("conflict", result.stderr)
        self.assertEqual(self.origin_head(), other_head)

    def test_huge_digit_attempt_limit_is_rejected(self):
        self.stage_run()
        result = self.publish(self.runner, PUBLISH_MAX_ATTEMPTS="9" * 30)
        self.assertEqual(result.returncode, 2, result.stderr)

    def test_invalid_attempt_limits_are_rejected(self):
        before = self.origin_head()
        self.stage_run()
        for bad in ("abc", "0", "-1", "11", "", "3; true"):
            with self.subTest(limit=bad):
                result = self.publish(self.runner, PUBLISH_MAX_ATTEMPTS=bad)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(self.origin_head(), before)

    def test_retries_are_bounded(self):
        hook = self.origin / "hooks" / "pre-receive"
        counter = self.tmp / "attempts"
        hook.write_text(f'#!/bin/sh\necho x >> "{counter}"\necho rejected >&2\nexit 1\n')
        hook.chmod(0o755)
        before = self.origin_head()
        self.stage_run()
        result = self.publish(self.runner)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(counter.read_text().split()), 3)
        self.assertEqual(self.origin_head(), before)

    def test_attempt_limit_is_configurable(self):
        hook = self.origin / "hooks" / "pre-receive"
        counter = self.tmp / "attempts"
        hook.write_text(f'#!/bin/sh\necho x >> "{counter}"\nexit 1\n')
        hook.chmod(0o755)
        self.stage_run()
        self.assertEqual(self.publish(self.runner, PUBLISH_MAX_ATTEMPTS="2").returncode, 1)
        self.assertEqual(len(counter.read_text().split()), 2)

    def test_unchanged_inputs_change_only_readiness(self):
        self.stage_run()
        self.assertEqual(self.publish(self.runner).returncode, 0)
        before = self.origin_head()
        self.recompute(self.runner, now="t2")  # same inputs, later run
        result = self.publish(self.runner)
        self.assertEqual(result.returncode, 0, result.stderr)
        changed = self.git(self.origin, "diff", "--name-only", before, "main").split()
        self.assertEqual(changed, ["data/readiness.txt"])

    def test_nothing_to_commit_is_a_noop(self):
        before = self.origin_head()
        self.recompute(self.runner)  # identical to the committed state
        result = self.publish(self.runner)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.origin_head(), before)


if __name__ == "__main__":
    unittest.main()
