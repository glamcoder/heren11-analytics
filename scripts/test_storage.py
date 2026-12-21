"""Public migration contracts exercised without network or private files."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import authoring_bundle
import recording_aggregate
import regenerate
import storage


class MatchStorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.match = self.root / "data/2026-27/matches/123"
        self.match.mkdir(parents=True)
        self.video = self.root / "data/analytics/video"
        self.video.mkdir(parents=True)
        (self.root / "data/layout.json").write_text('{"version":2,"season":"2026-27"}')

    def test_withdraw_stale_products_and_protect_inputs(self):
        work = self.root / "temporary"
        team = {"season": "2026-27", "match_id": "123"}
        source = work / "matches/123.json"
        player = work / "player-analysis/123.json"
        storage.save(source, storage.encode(team))
        storage.save(player, storage.encode({"players": {}}))
        storage.publish_statistics(self.root, work)
        stats = self.match / "statistics.json"
        before = stats.stat().st_mtime_ns
        storage.publish_statistics(self.root, work)
        self.assertEqual(stats.stat().st_mtime_ns, before)
        self.assertIsNotNone(recording_aggregate.check_out_path(stats, self.video))
        self.assertIsNotNone(recording_aggregate.check_out_path(self.match / "rallies.csv", self.video))
        self.assertEqual(json.loads(stats.read_bytes())["team"], team)
        player.unlink()
        storage.publish_statistics(self.root, work)
        self.assertIsNone(json.loads(stats.read_bytes())["player_analysis"])
        source.unlink()
        storage.publish_statistics(self.root, work)
        self.assertFalse(stats.exists())

    def test_player_inputs_invalidate_statistics(self):
        work = self.root / "temporary"
        source = work / "matches/123.json"
        storage.save(source, storage.encode({"season": "2026-27", "match_id": "123"}))
        stats = self.match / "statistics.json"
        names = ("player-actions.json", "anchors.json", "roster.json")
        storage.publish_statistics(self.root, work)
        doc = json.loads(stats.read_bytes())
        self.assertIsNone(doc["player_analysis"])
        self.assertEqual(doc["player_inputs"], dict.fromkeys(names))
        self.assertFalse(storage.player_inputs_stale(self.match, doc))
        self.assertTrue(storage.player_inputs_stale(self.match, {"player_analysis": None}))

        for name in names:
            with self.subTest(name=name):
                path = self.match / name
                path.write_bytes(b"first")
                self.assertTrue(storage.player_inputs_stale(self.match, doc))
                storage.publish_statistics(self.root, work)
                doc = json.loads(stats.read_bytes())
                self.assertEqual(doc["player_inputs"][name], hashlib.sha256(b"first").hexdigest())
                self.assertFalse(storage.player_inputs_stale(self.match, doc))

                path.write_bytes(b"second")
                self.assertTrue(storage.player_inputs_stale(self.match, doc))
                storage.publish_statistics(self.root, work)
                doc = json.loads(stats.read_bytes())
                self.assertEqual(doc["player_inputs"][name], hashlib.sha256(b"second").hexdigest())
                self.assertFalse(storage.player_inputs_stale(self.match, doc))

                path.unlink()
                self.assertTrue(storage.player_inputs_stale(self.match, doc))
                storage.publish_statistics(self.root, work)
                doc = json.loads(stats.read_bytes())
                self.assertIsNone(doc["player_inputs"][name])
                self.assertFalse(storage.player_inputs_stale(self.match, doc))

    def test_saved_products_are_world_readable(self):
        target = self.root / "out" / "product.json"
        storage.save(target, b"{}\n")
        self.assertEqual(target.stat().st_mode & 0o777, 0o644)

    def test_season_mismatch_withdraws_stale_statistics(self):
        work = self.root / "work"
        (work / "matches").mkdir(parents=True)
        mid = self.match.name
        (work / "matches" / f"{mid}.json").write_text(json.dumps({"season": "1999-00"}))
        stats = self.match / "statistics.json"
        stats.write_text("{}")
        storage.publish_statistics(self.root, work)
        self.assertFalse(stats.exists())

    def test_rollover_requires_complete_new_week(self):
        (self.root / "data/readiness.json").write_text('{"report_week":"2026-W52"}')
        history = self.root / "data/analytics/history/2026-27"
        bundles = self.root / "data/authoring/2026-27"
        for folder in (history, bundles):
            folder.mkdir(parents=True)
            (folder / "2026-W50.json").write_text("{}")
        (history / "2026-W52.json").write_text("{}")
        regenerate.retire_previous_week(self.root)
        self.assertTrue((bundles / "2026-W50.json").exists())
        (bundles / "2026-W52.json").write_text("{}")
        regenerate.retire_previous_week(self.root)
        for folder in (history, bundles):
            self.assertEqual(list(folder.iterdir()), [folder / "2026-W52.json"])

    def test_recording_blockers_stay_separate_from_league(self):
        code = "artifact_stale:data/2026-27/matches/123/statistics.json"
        self.assertEqual(authoring_bundle.recording_blocking({"blocking": [code, "stale_fetch"]}), [code])
