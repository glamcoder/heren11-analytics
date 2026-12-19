import importlib.util
import json
import unittest
from pathlib import Path

import tag_compile as tc

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("sync_tags", REPO / "deploy/tagger/sync_tags.py")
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

    def test_broken_line_is_not_spread(self):
        with self.assertRaises(tc.TagError):
            sync.plan({}, {"1": {"tags.jsonl": '{"type":"rally","set":9}\n'}}, "pull")


if __name__ == "__main__":
    unittest.main()
