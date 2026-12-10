import hashlib
import json
import unittest
import tempfile
from pathlib import Path
from sync import write_json, rss_semantic

class SyncTests(unittest.TestCase):
    def test_json_noop(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"data.json"
            self.assertTrue(write_json(p, {"b":2,"a":[1,2]}))
            before = p.read_bytes()
            self.assertFalse(write_json(p, {"a":[1,2],"b":2}))
            self.assertEqual(before,p.read_bytes())
            self.assertTrue(write_json(p, {"a":[2,1],"b":2}))
    def test_rss_timestamp(self):
        a = b"<rss><channel><lastBuildDate>A</lastBuildDate><item><title>1-3</title></item></channel></rss>"
        self.assertEqual(rss_semantic(a),rss_semantic(a.replace(b">A<",b">B<")))
        self.assertNotEqual(rss_semantic(a),rss_semantic(a.replace(b"1-3",b"3-1")))

class ManifestTests(unittest.TestCase):
    def test_manifest_lists_only_recorded_files(self):
        import os
        import sync
        with tempfile.TemporaryDirectory() as d:
            target = Path(d)/"fetched.txt"
            saved = list(sync.FETCHED)
            sync.FETCHED.clear()
            old = os.environ.get("SYNC_FETCHED_MANIFEST")
            os.environ["SYNC_FETCHED_MANIFEST"] = str(target)
            try:
                sync.record("raw/a.xml")
                sync.record(Path("data/overlay/game-1.json"))
                sync.record("raw/a.xml")
                sync.write_manifest()
                self.assertEqual(target.read_text().split(), ["data/overlay/game-1.json", "raw/a.xml"])
            finally:
                sync.FETCHED[:] = saved
                if old is None:
                    del os.environ["SYNC_FETCHED_MANIFEST"]
                else:
                    os.environ["SYNC_FETCHED_MANIFEST"] = old


class StagingAndCoverageTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_successful_feeds_are_staged_when_a_sibling_fails(self):
        import contextlib
        import io
        import os
        from unittest import mock
        import sync
        rss = b"<rss><channel><item><title>t</title></item></channel></rss>"

        class Response(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake_open(req, timeout=None):
            if "resultaten" in req.full_url and "team" not in req.full_url:
                raise OSError("boom")
            return Response(rss)

        staging = self.root / "staging"
        cwd = os.getcwd()
        os.chdir(self.root)
        try:
            with mock.patch.dict(os.environ, {"SYNC_STAGING_DIR": str(staging)}), \
                    mock.patch.object(sync.urllib.request, "urlopen", fake_open), \
                    contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(OSError):
                    sync.main()
        finally:
            os.chdir(cwd)
        staged = sorted(p.name for p in staging.glob("*.xml"))
        self.assertEqual(staged, ["fixtures.xml", "hs11-fixtures.xml", "hs11-results.xml", "standings.xml"])
        meta = json.loads((staging / "standings.meta.json").read_text())
        self.assertEqual(meta["sha256"], hashlib.sha256(rss).hexdigest())
        self.assertIn("fetched_at", meta)
        self.assertFalse((self.root / "raw").exists())  # repository files only written after all succeed

    def test_overlay_coverage_is_recomputed_from_tree_keeping_run_status(self):
        import sync
        folder = self.root / "data/overlay"
        folder.mkdir(parents=True)
        (folder / "games.json").write_text(json.dumps([{"id": 1}, {"id": 2}]))
        (folder / "game-1.json").write_text("{}")
        saved = self.root / "run-status.json"
        saved.write_text(json.dumps({"attempted_at": "2026-12-07T08:00:00+00:00", "errors": {"games/2/log": "timeout"}}))
        sync.overlay_coverage_only(folder, saved)
        status = json.loads((folder / "status.json").read_text())
        self.assertEqual(status["missing_ids"], ["2"])
        (folder / "game-2.json").write_text("{}")  # a concurrent writer archived game 2
        sync.overlay_coverage_only(folder, saved)
        status = json.loads((folder / "status.json").read_text())
        self.assertEqual((status["archived_ids"], status["missing_ids"]), (["1", "2"], []))
        self.assertEqual(status["attempted_at"], "2026-12-07T08:00:00+00:00")
        self.assertEqual(status["errors"], {"games/2/log": "timeout"})

    def test_overlay_status_is_not_in_the_restore_manifest(self):
        import sync
        text = Path(sync.__file__).read_text()
        self.assertNotIn('record(folder/"status.json")', text)
