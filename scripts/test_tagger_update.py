import base64
import http.client
import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps/tagger"))
import tagger_server as ts  # noqa: E402
import tagger_update as tu  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SEASON, MATCH = "2026-27", "2017474"
PW = "correct-horse-battery"
TOKEN = "github_pat_TESTSECRET123"


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True,
                          env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x", "GIT_COMMITTER_NAME": "t",
                               "GIT_COMMITTER_EMAIL": "t@x", "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
                               "HOME": "/tmp"}).stdout.strip()


def copy_match(src_root, dest_root, match_id):
    rel = Path("data") / SEASON / "matches" / match_id
    (dest_root / rel).mkdir(parents=True, exist_ok=True)
    for name in ("manifest.json", "rallies.csv"):
        shutil.copy2(src_root / rel / name, dest_root / rel / name)


class UpdaterTest(unittest.TestCase):
    """Pulls from a local repository standing in for GitHub."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.origin = self.tmp / "origin"
        self.origin.mkdir()
        git("init", "--quiet", "-b", "main", cwd=self.origin)
        copy_match(REPO, self.origin, MATCH)
        self.commit("one match")
        # The deployed copy: no matches at all, and no REVISION_DATE (an older deploy).
        self.app = self.tmp / "app"
        (self.app / "recordings/matches" / SEASON).mkdir(parents=True)
        self.data = self.tmp / "data"
        self.up = tu.Updater(self.data, "owner/repo", remote_url=f"file://{self.origin}", fallback=self.app)

    def commit(self, msg):
        git("add", "-A", cwd=self.origin)
        git("commit", "--quiet", "-m", msg, cwd=self.origin)
        return git("rev-parse", "HEAD", cwd=self.origin)

    def snapshots(self):
        return sorted(d.name for d in (self.data / "snapshots").iterdir())

    def test_pull_makes_new_matches_visible(self):
        app = ts.Tagger(self.app, SEASON, updater=self.up)
        self.assertEqual(app.matches(), [])
        st = self.up.start(background=False)
        self.assertEqual(st["state"], "done")
        self.assertTrue(st["changed"])
        self.assertEqual(st["current"]["source"], "github")
        self.assertEqual(st["current"]["sha"], git("rev-parse", "HEAD", cwd=self.origin))
        self.assertEqual([m["match_id"] for m in app.matches()], [MATCH])
        # Tags stay in the deployed copy's work folder, not in the snapshot.
        self.assertEqual(app.paths(MATCH)["tagging"], self.app / "recordings/work" / MATCH / "tagging")
        self.assertTrue(app.match(MATCH)["rows"])

    def test_pull_again_without_changes(self):
        self.up.start(background=False)
        before = self.snapshots()
        st = self.up.start(background=False)
        self.assertEqual((st["state"], st["changed"]), ("done", False))
        self.assertEqual(self.snapshots(), before)

    def test_keeps_current_and_previous_snapshot(self):
        shas = [self.up.start(background=False)["sha"]]
        for i in range(2):
            (self.origin / f"note{i}.txt").write_text(str(i))
            self.commit(f"change {i}")
            st = self.up.start(background=False)
            self.assertTrue(st["changed"])
            shas.append(st["sha"])
        self.assertEqual(self.snapshots(), sorted(s[:12] for s in shas[1:]))
        self.assertEqual(self.up.current()[1]["sha"], shas[-1])

    def test_newer_deploy_wins(self):
        self.up.start(background=False)
        (self.app / "REVISION").write_text("abc123\n")
        (self.app / "REVISION_DATE").write_text("2999-01-01T00:00:00+00:00\n")
        root, info = self.up.current()
        self.assertIsNone(root)
        self.assertEqual((info["source"], info["sha"]), ("deploy", "abc123"))
        (self.app / "REVISION_DATE").write_text("2000-01-01T00:00:00+00:00\n")
        self.assertEqual(self.up.current()[1]["source"], "github")

    def test_failure_is_reported_without_the_token(self):
        up = tu.Updater(self.data, "owner/repo", token=TOKEN, remote_url=f"file://{self.tmp}/missing-{TOKEN}")
        st = up.start(background=False)
        self.assertEqual(st["state"], "failed")
        self.assertNotIn(TOKEN, st["error"])
        self.assertIsNone(st["current"])

    def test_one_pull_at_a_time(self):
        self.up.job = {"state": "running"}
        with self.assertRaises(tu.UpdateError):
            self.up.start(background=False)


class UpdateEndpointTest(unittest.TestCase):
    class FakeUpdater:
        def __init__(self):
            self.busy, self.started = False, []

        def current(self):
            return None, None

        def status(self):
            return {"state": "running" if self.started else "idle", "current": None}

        def start(self, by=None):
            if self.busy:
                raise tu.UpdateError("a pull is already running")
            self.started.append(by)
            return {"state": "running"}

    def serve(self, updater):
        app = ts.Tagger(REPO, SEASON, ts.Auth("hs11", PW), updater=updater)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), ts.make_handler(app))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        self.port = httpd.server_address[1]

    def call(self, method, path, body=None, **hdrs):
        auth = "Basic " + base64.b64encode(f"hs11:{PW}".encode()).decode()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        with redirect_stderr(io.StringIO()):
            c.request(method, path, body=body, headers={"Authorization": auth, **hdrs})
            r = c.getresponse()
            data = json.loads(r.read() or b"null")
        c.close()
        return r.status, data

    def test_pull_flow(self):
        up = self.FakeUpdater()
        self.serve(up)
        json_hdr = {"Content-Type": "application/json"}
        self.assertTrue(self.call("GET", "/api/config")[1]["update"])
        self.assertEqual(self.call("GET", "/api/update")[1]["state"], "idle")
        self.assertEqual(self.call("POST", "/api/update", '{"by": "ZQ"}', **json_hdr)[0], 202)
        self.assertEqual(up.started, ["ZQ"])
        up.busy = True
        self.assertEqual(self.call("POST", "/api/update", "{}", **json_hdr)[0], 409)
        # A cross-site request never reaches the job.
        self.assertEqual(self.call("POST", "/api/update", "{}", **json_hdr, Origin="https://evil.example")[0], 403)
        self.assertEqual(up.started, ["ZQ"])

    def test_off_without_data_dir(self):
        self.serve(None)
        self.assertFalse(self.call("GET", "/api/config")[1]["update"])
        self.assertEqual(self.call("GET", "/api/update")[0], 404)
        self.assertEqual(self.call("POST", "/api/update", "{}", **{"Content-Type": "application/json"})[0], 404)

    def test_needs_login(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(ts.main(["--port", "0"], {"TAGGER_DATA_DIR": "/tmp/x"}), 2)


if __name__ == "__main__":
    unittest.main()
