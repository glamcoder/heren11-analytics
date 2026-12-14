import contextlib
import io
import unittest
from pathlib import Path
from unittest import mock

import regenerate as reg


class RegenerateTests(unittest.TestCase):
    def test_sync_mode_command_order_and_exit_10_tolerated(self):
        calls = []

        def fake_run(cmd, cwd=None):
            calls.append((Path(cmd[1]).name, cmd[2:], cwd))
            rc = 10 if Path(cmd[1]).name == "readiness.py" else 0
            return mock.Mock(returncode=rc)

        with mock.patch.object(reg.subprocess, "run", side_effect=fake_run):
            rc = reg.main(["--mode", "sync", "--fetched-at", "2026-12-14T10:00:00+00:00", "--root", "."])

        self.assertEqual(rc, 0)
        self.assertEqual(
            [(s, a) for s, a, _ in calls],
            [
                ("analyze.py", []),
                ("analyze_recordings.py", []),
                ("readiness.py", ["--fetched-at", "2026-12-14T10:00:00+00:00"]),
                ("authoring_bundle.py", ["--from-readiness"]),
                ("authoring_bundle.py", ["--check-latest"]),
            ],
        )

    def test_recordings_mode_command_order(self):
        calls = []

        def fake_run(cmd, cwd=None):
            calls.append((Path(cmd[1]).name, cmd[2:]))
            return mock.Mock(returncode=0)

        with mock.patch.object(reg.subprocess, "run", side_effect=fake_run):
            self.assertEqual(reg.main(["--mode", "recordings"]), 0)

        self.assertEqual(
            calls,
            [
                ("analyze_recordings.py", []),
                ("readiness.py", ["--carry-fetched-at"]),
                ("authoring_bundle.py", ["--from-readiness"]),
                ("authoring_bundle.py", ["--check-latest"]),
            ],
        )

    def test_failure_propagates_and_missing_fetched_at_rejected(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(reg.main(["--mode", "sync"]), 1)

        def fail_step(cmd, cwd=None):
            return mock.Mock(returncode=2 if Path(cmd[1]).name == "readiness.py" else 0)

        with mock.patch.object(reg.subprocess, "run", side_effect=fail_step), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(reg.main(["--mode", "recordings"]), 1)


if __name__ == "__main__":
    unittest.main()
