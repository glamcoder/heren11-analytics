import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import tag_compile as tc

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("sync_tags", REPO / "apps/deploy/sync_tags.py")
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


def ev(player, at):
    return json.dumps({"type": "rally", "set": 1, "rally": 5, "outcome": "kill", "player": player,
                       "at": f"2026-12-19T{at}:00:00+00:00"}, separators=(",", ":"))


class SyncPlanTest(unittest.TestCase):
    def test_pull_appends_only_missing_lines(self):
        a, b, c = ev(7, "10"), ev(8, "11"), ev(9, "12")
        local = {"2017474": {"tags.jsonl": f"{a}\n{c}\n"}}
        remote = {"2017474": {"tags.jsonl": f"{a}\n{b}\n"}, "2017479": {"tags.jsonl": f"{a}\n"}}
        changes, _ = sync.plan(local, remote, "pull")
        self.assertEqual(changes["2017474"]["append"], [b])
        self.assertEqual(changes["2017479"]["append"], [a])
        # After appending, the newest event still wins regardless of file order.
        merged = sync.lines_of(local["2017474"]["tags.jsonl"]) + changes["2017474"]["append"]
        self.assertEqual(tc.replay(merged)["rallies"]["1:5"]["player"], 9)

    def test_push_is_the_mirror(self):
        a, b = ev(7, "10"), ev(8, "11")
        changes, _ = sync.plan({"1": {"tags.jsonl": f"{a}\n{b}\n"}}, {"1": {"tags.jsonl": f"{a}\n"}}, "push")
        self.assertEqual(changes, {"1": {"append": [b], "videos": None}})

    def test_in_sync_means_nothing_to_do(self):
        a = ev(7, "10")
        self.assertEqual(sync.plan({"1": {"tags.jsonl": a}}, {"1": {"tags.jsonl": a + "\n"}}, "pull"), ({}, []))

    def test_videos_json_copied_only_when_absent(self):
        changes, notes = sync.plan({}, {"1": {"videos.json": "{}"}}, "pull")
        self.assertEqual(changes["1"]["videos"], "{}")
        changes, notes = sync.plan({"1": {"videos.json": '{"a":1}'}}, {"1": {"videos.json": "{}"}}, "pull")
        self.assertEqual(changes, {})
        self.assertTrue(notes)

    def test_same_second_conflict_converges_after_pull_then_push(self):
        # Two machines save different tags for one rally within the same second
        # (old one-second stamps): after syncing, both must pick the same tag.
        mac, nas = ev(7, "10"), ev(8, "10")
        local, remote = {"1": {"tags.jsonl": mac + "\n"}}, {"1": {"tags.jsonl": nas + "\n"}}
        pulled, _ = sync.plan(local, remote, "pull")
        local_log = sync.lines_of(local["1"]["tags.jsonl"]) + pulled["1"]["append"]
        pushed, _ = sync.plan({"1": {"tags.jsonl": "\n".join(local_log)}}, remote, "push")
        remote_log = sync.lines_of(remote["1"]["tags.jsonl"]) + pushed["1"]["append"]
        self.assertNotEqual(local_log, remote_log)  # same events, opposite file order
        self.assertEqual(sorted(local_log), sorted(remote_log))
        pick = lambda log: tc.replay(log)["rallies"]["1:5"]["player"]
        self.assertEqual(pick(local_log), pick(remote_log))

    def test_broken_line_is_not_spread(self):
        with self.assertRaises(tc.TagError):
            sync.plan({}, {"1": {"tags.jsonl": '{"type":"rally","set":9}\n'}}, "pull")


# Stands in for docker: notes each call with its folder, and answers from marker files next to it.
FAKE_DOCKER = """#!/bin/sh
here=$(dirname "$0")
echo "$(basename "$(dirname "$PWD")")/$(basename "$PWD") $*" >> "$here/calls"
case "$*" in
  "compose version") ;;
  *"config --services") echo tagger; echo cloudflared; grep -q '^  roster:' compose.yaml && echo roster ;;
  *"exec -T roster"*) [ ! -e "$here/roster-broken" ] ;;
  *"ps -q cloudflared") [ -e "$here/tunnel-gone" ] || echo abc ;;
  "inspect "*) echo running ;;
  *" up "*) rm -f "$here/tunnel-gone" ;;
esac
"""
OLD, NEW = "deploy/tagger", "apps/deploy"


class NasScriptTest(unittest.TestCase):
    """apps/deploy/nas.sh in a temporary folder, with a dummy docker: no container is touched."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.nas = self.tmp / "nas"
        self.nas.mkdir()
        self.docker = self.tmp / "fake-docker"
        self.docker.write_text(FAKE_DOCKER, encoding="utf-8")
        self.docker.chmod(0o755)
        (self.nas / ".env").write_text("A=1\n", encoding="utf-8")

    def release(self, folder, place, revision):
        d = self.nas / folder / place
        d.mkdir(parents=True)
        roster = "  roster:\n" if place == NEW else ""
        (d / "compose.yaml").write_text(f"services:\n  tagger:\n{roster}  cloudflared:\n", encoding="utf-8")
        (self.nas / folder / "REVISION").write_text(revision, encoding="utf-8")

    def run_nas(self, *command):
        return subprocess.run(["sh", str(REPO / NEW / "nas.sh"), str(self.nas), *command], capture_output=True, text=True,
                              env={"PATH": os.environ["PATH"], "DOCKER": str(self.docker), "WAIT_TRIES": "1"}, check=False)

    def revision(self):
        return (self.nas / "app/REVISION").read_text(encoding="utf-8")

    def test_compose_runs_both_apps_and_the_tunnel(self):
        text = (REPO / NEW / "compose.yaml").read_text(encoding="utf-8")
        self.assertIn("depends_on: [tagger, roster]", text)
        self.assertNotIn("ports:", text)  # the tunnel is the only way in
        self.assertIn("ROSTER_WRITERS: ${ROSTER_WRITERS:-}", text)  # read-only unless set
        for path in ("apps/roster/server.py", "apps/tagger/tagger_server.py"):
            self.assertTrue((REPO / path).is_file(), path)

    def test_upgrade_from_the_tagger_only_release(self):
        self.release("app", OLD, "old")
        self.release("app.new", NEW, "new")
        r = self.run_nas("activate")
        self.assertEqual((r.returncode, self.revision()), (0, "new"), r.stderr)
        self.assertIn("roster is up", r.stdout)
        self.assertTrue((self.nas / "app.old" / OLD / "compose.yaml").is_file())

    def test_broken_roster_goes_back_to_the_release_without_it(self):
        self.release("app", OLD, "old")
        self.release("app.new", NEW, "new")
        (self.tmp / "roster-broken").touch()
        r = self.run_nas("activate")
        self.assertEqual((r.returncode, self.revision()), (1, "old"))
        self.assertIn("tagger is up: revision old", r.stdout)
        self.assertRegex((self.tmp / "calls").read_text(encoding="utf-8"), r"deploy/tagger compose .* up -d")

    def test_rollback_to_the_old_layout(self):
        self.release("app", NEW, "new")
        self.release("app.old", OLD, "old")
        r = self.run_nas("rollback")
        self.assertEqual((r.returncode, self.revision()), (0, "old"), r.stderr)
        self.assertNotIn("roster", r.stdout)

    def ups(self):
        """The `compose up` calls so far, without the folder and project options."""
        calls = (self.tmp / "calls").read_text(encoding="utf-8").splitlines()
        return [c.split(" up ", 1)[1] for c in calls if " up " in c]

    def test_deploy_recreates_the_apps_but_keeps_the_tunnel(self):
        self.release("app", NEW, "old")
        self.release("app.new", NEW, "new")
        self.assertEqual(self.run_nas("activate").returncode, 0)
        self.assertEqual(self.ups(), ["-d --build --force-recreate --remove-orphans tagger roster",
                                      "-d --no-deps cloudflared"])

    def test_with_tunnel_restarts_the_tunnel_too(self):
        self.release("app", NEW, "new")
        self.assertEqual(self.run_nas("restart", "--with-tunnel").returncode, 0)
        self.assertEqual(self.ups()[-1], "-d --no-deps --force-recreate cloudflared")

    def test_unknown_option_changes_nothing(self):
        self.release("app.new", NEW, "new")
        self.assertEqual(self.run_nas("activate", "--with-tunel").returncode, 1)
        self.assertTrue((self.nas / "app.new").is_dir())
        self.assertFalse((self.tmp / "calls").exists())

    def test_status_notices_a_missing_tunnel_and_restart_brings_it_back(self):
        self.release("app", NEW, "new")
        (self.tmp / "tunnel-gone").touch()
        self.assertIn("tunnel: NOT running", self.run_nas("status").stdout)
        self.assertEqual(self.run_nas("restart").returncode, 0)
        out = self.run_nas("status").stdout
        self.assertIn("tunnel: running", out)
        self.assertIn("roster: answering", out)


# Stands in for ssh: notes each call, and runs remote commands here.
FAKE_SSH = """#!/bin/sh
here=$(dirname "$0")
echo "$*" >> "$here/ssh-calls"
case " $* " in *" -fN "*|*" -O exit "*) exit 0 ;; esac
for last; do :; done
exec sh -c "$last"
"""


class DeployScriptTest(unittest.TestCase):
    """apps/deploy/deploy.sh against a temporary folder, with a dummy ssh and docker."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        for name, text in (("ssh", FAKE_SSH), ("fake-docker", FAKE_DOCKER)):
            (self.tmp / name).write_text(text, encoding="utf-8")
            (self.tmp / name).chmod(0o755)
        self.nas = self.tmp / "nas"
        (self.tmp / "remote.env").write_text(
            f"NAS_SSH=nas\nNAS_DIR={self.nas}\nNAS_DOCKER={self.tmp}/fake-docker\n", encoding="utf-8")
        (self.tmp / ".env").write_text(
            f"TAGGER_ACCESS_DOMAIN=team.cloudflareaccess.com\nTAGGER_ACCESS_AUD={'0' * 64}\n"
            f"TAGGER_ORIGIN=https://tagger.example.com\nTUNNEL_TOKEN={'x' * 60}\nPUID=1\nPGID=1\n", encoding="utf-8")

    def deploy(self, *args):
        return subprocess.run(["bash", str(REPO / NEW / "deploy.sh"), *args], capture_output=True, text=True, check=False,
                              env={"PATH": f"{self.tmp}:{os.environ['PATH']}", "HOME": str(self.tmp), "WAIT_TRIES": "1",
                                   "TAGGER_DEPLOY_ENV": str(self.tmp / ".env"),
                                   "TAGGER_REMOTE_ENV": str(self.tmp / "remote.env")})

    def test_deploy_logs_in_once_and_ships_the_release(self):
        r = self.deploy("deploy", "--with-tunnel")
        self.assertEqual(r.returncode, 0, r.stderr)
        calls = [c for c in (self.tmp / "ssh-calls").read_text(encoding="utf-8").splitlines() if c.startswith("-o ")]
        self.assertEqual(sum(" -fN " in c for c in calls), 1)
        self.assertEqual(len({c.split()[1] for c in calls}), 1)  # every call shares the one connection
        self.assertIn("-O exit", calls[-1])
        self.assertFalse(Path(calls[0].split()[1].split("=", 1)[1]).parent.exists())
        self.assertTrue((self.nas / "app/apps/deploy/nas.sh").is_file())
        self.assertIn(f"'{self.nas}' activate --with-tunnel", calls[-2])

    def test_check_creates_nothing(self):
        r = self.deploy("check")
        self.assertIn("doesn't exist yet: deploy creates it", r.stdout + r.stderr)
        self.assertFalse(self.nas.exists())

    def test_with_tunnel_is_refused_where_it_means_nothing(self):
        r = self.deploy("status", "--with-tunnel")
        self.assertEqual(r.returncode, 1)
        self.assertFalse((self.tmp / "ssh-calls").exists())


if __name__ == "__main__":
    unittest.main()
