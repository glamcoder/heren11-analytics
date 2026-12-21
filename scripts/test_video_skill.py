import contextlib
import csv
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL_SCRIPTS = REPO / ".agents/skills/volleyball-match-analysis/scripts"
if str(SKILL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKILL_SCRIPTS))

import export_helper  # noqa: E402
from analyze_recordings import FIELDS_V11  # noqa: E402


class ExportHelperTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "scripts").mkdir()
        for name in ("analyze_recordings.py", "discover_videos.py", "player_analytics.py",
                     "rotation_pilot.py", "score_flow_insights.py", "roster.py"):
            (self.root / "scripts" / name).symlink_to(REPO / "scripts" / name)
        (self.root / "data/overlay").mkdir(parents=True)
        norm = {
            "results": [{
                "url": "https://api.nevobo.nl/permalink/wedstrijd/999999999",
                "date": "2099-09-01T20:00:00+02:00",
                "home": "Spaarnestad HS 11",
                "away": "Opponent HS 1",
                "home_sets": 3, "away_sets": 0,
                "set_scores": [[25, 20], [25, 18], [25, 19]],
            }]
        }
        (self.root / "data/normalized.json").write_text(json.dumps(norm))
        game = {
            "id": 77,
            "start": "2099-09-01T20:00:00+02:00",
            "home": {"name": "Spaarnestad HS 11"},
            "guest": {"name": "Opponent HS 1"},
            "sets": [{
                "number": 1, "history": "full", "score": [2, 0],
                "events": [
                    {"type": "point", "team": "home", "score": [1, 0], "offsetMs": 10000},
                    {"type": "point", "team": "home", "score": [2, 0], "offsetMs": 25000},
                ],
            }],
        }
        (self.root / "data/overlay/games.json").write_text(json.dumps([{"id": 77}]))
        (self.root / "data/overlay/game-77.json").write_text(json.dumps(game))

    def run_helper(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = export_helper.main(["--root", str(self.root), *args])
        return rc, out.getvalue(), err.getvalue()

    def test_init_scaffolds_valid_skeleton_and_overlay_hint_without_prefilling_csv(self):
        work = self.root / "work/999999999"
        rc, out, err = self.run_helper("init", "--match-id", "999999999", "--work", str(work), "--allow-no-video")
        self.assertEqual(rc, 0, err)
        info = json.loads(out)
        self.assertEqual(info["overlay_game_id"], 77)
        self.assertTrue(info["overlay_hint"])

        hint = json.loads((work / "overlay-hint.json").read_text())
        self.assertEqual(len(hint["sets"][0]["events"]), 2)
        with (work / "export/rallies.csv").open(newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            self.assertEqual(tuple(reader.fieldnames or []), FIELDS_V11)
            self.assertEqual(list(reader), [])

        manifest = json.loads((work / "export/manifest.json").read_text())
        self.assertFalse(manifest["approved_for_publication"])
        self.assertEqual(manifest["overlay_game_id"], 77)
        self.assertIsNone(json.loads((work / "context.json").read_text())["roster"])

    def test_install_without_evidence_preserves_existing_accepted_match(self):
        from unittest import mock
        dest = self.root / "data/2026-27/matches/999999999"
        dest.mkdir(parents=True)
        (dest / "manifest.json").write_text("original manifest")
        (dest / "player-actions.json").write_text("accepted evidence")
        manifest = {"season": "2026-27", "nevobo_match_id": "999999999"}
        with mock.patch.object(export_helper, "_rehash_work", return_value=(manifest, 1)), \
             mock.patch.object(export_helper, "_run_validate", return_value=({}, 0)):
            rc, _, err = self.run_helper("install", str(self.root / "work"), "--no-player-evidence")
        self.assertEqual(rc, 2)
        self.assertIn("accepted player evidence", err)
        self.assertEqual((dest / "manifest.json").read_text(), "original manifest")
        self.assertEqual((dest / "player-actions.json").read_text(), "accepted evidence")

    def test_init_discovers_canonical_video_from_recordings_folder(self):
        from unittest import mock
        import vbutil
        video_dir = self.root / "recordings/video"
        video_dir.mkdir(parents=True)
        video = video_dir / "20990901-Spaarnestad HS 11-vs-Opponent HS 1.mp4"
        video.touch()
        work = self.root / "work/999999999"
        info = {"duration": 12.5, "width": 1920, "height": 1080, "fps": 30.0}
        with mock.patch.object(vbutil, "probe", return_value=info):
            rc, out, err = self.run_helper("init", "--match-id", "999999999", "--work", str(work))
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["video_parts"], 1)
        context = json.loads((work / "context.json").read_text())
        self.assertEqual(context["videos"][0]["video_id"], "part1")
        self.assertEqual(Path(context["videos"][0]["local_path"]).name, video.name)

    def test_init_exposes_official_roster_in_context(self):
        from test_roster import make_roster
        path = self.root / "data/rosters/2026-27/999999999.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(make_roster([7, 112, 200], libero=(200,), captain=112)))
        work = self.root / "work/999999999"
        rc, out, err = self.run_helper("init", "--match-id", "999999999", "--work", str(work), "--allow-no-video")
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["roster_numbers"], [7, 112, 200])
        context = json.loads((work / "context.json").read_text())
        self.assertEqual((context["roster"]["liberos"], context["roster"]["captain"]), ([200], 112))
        self.assertTrue((work / "player-evidence/player-actions.json").is_file())
        self.assertTrue((work / "player-evidence/anchors.json").is_file())
        self.assertTrue((work / "checkpoint.json").is_file())

    def test_rehash_checks_sorting_and_approve(self):
        work = self.root / "work/999999999"
        self.run_helper("init", "--match-id", "999999999", "--work", str(work), "--allow-no-video")
        rallies = work / "export/rallies.csv"
        row1 = dict(zip(FIELDS_V11, [1, 1, "part1", 10, 15, 0, 0, 1, 0, "us", "observed", "us", "ace",
                                     "us", "high", "high", "high", "full", "reviewed", 18, "serve", "high"]))
        row2 = dict(zip(FIELDS_V11, [1, 2, "part1", 20, 25, 1, 0, 2, 0, "us", "inferred", "us", "kill",
                                     "us", "high", "high", "high", "full", "reviewed", 28, "transition", "high"]))
        with rallies.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, FIELDS_V11, lineterminator="\n")
            w.writeheader()
            w.writerow(row2)
            w.writerow(row1)
        rc, _, err = self.run_helper("rehash", str(work))
        self.assertEqual(rc, 2)
        self.assertIn("sorted", err)

        with rallies.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, FIELDS_V11, lineterminator="\n")
            w.writeheader()
            w.writerow(row1)
            w.writerow(row2)
        rc, out, err = self.run_helper("rehash", str(work), "--approve")
        self.assertEqual(rc, 0, err)
        res = json.loads(out)
        self.assertTrue(res["approved_for_publication"])
        self.assertEqual(res["sha256"]["rallies.csv"], hashlib.sha256(rallies.read_bytes()).hexdigest())

    def test_validate_end_to_end_and_compact_summary(self):
        fixture = REPO / "scripts/fixtures/player_pilot"
        work = self.root / "work/999999999"
        norm = {"results": [{
            "url": "https://api.nevobo.nl/permalink/wedstrijd/999999999",
            "date": "2026-11-01T20:00:00+01:00",
            "home": "Spaarnestad HS 11", "away": "Opponent HS 1",
            "home_sets": 3, "away_sets": 0, "set_scores": [[25, 2], [25, 0], [25, 0]],
        }]}
        (self.root / "data/normalized.json").write_text(json.dumps(norm))
        (self.root / "data/overlay/games.json").write_text("[]")
        rc, _, err = self.run_helper("init", "--match-id", "999999999", "--season", "2026-27",
                                     "--work", str(work), "--allow-no-video")
        self.assertEqual(rc, 0, err)

        with (work / "export/rallies.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, FIELDS_V11, lineterminator="\n")
            w.writeheader()
            us = them = 0
            for row in csv.DictReader((fixture / "rallies.csv").read_text().splitlines()):
                row.update(
                    score_us_before=us, score_them_before=them,
                    serving_source="observed", outcome="unknown", actor="unknown",
                    score_confidence="high", outcome_confidence="unknown",
                    visibility="full", review_status="reviewed",
                    t_score_change="", phase="unknown", phase_confidence="unknown",
                )
                us += row["winner"] == "us"
                them += row["winner"] == "them"
                w.writerow(dict(row, score_us_after=us, score_them_after=them))
        manifest = json.loads((work / "export/manifest.json").read_text())
        manifest["videos"] = [{"video_id": "synthetic", "duration_seconds": 100.0}]
        manifest["analytical_eligibility"]["technical_observations"] = True
        (work / "export/manifest.json").write_text(json.dumps(manifest))
        actions = json.loads((fixture / "actions.json").read_bytes())
        actions["season"] = "2026-27"
        actions["source_sha256"] = {}
        (work / "player-evidence/player-actions.json").write_text(json.dumps(actions))

        rc, out, err = self.run_helper("validate", str(work))
        self.assertEqual(rc, 0, err)
        summary = json.loads(out)
        self.assertEqual(summary["reconciliation"]["state"], "verified")
        self.assertEqual(summary["player_skills"]["serve"]["eligible"], 4)
        self.assertTrue((work / "stats.json").is_file())
        self.assertTrue((work / "player-stats.json").is_file())
        self.assertTrue((work / "rotation-stats.json").is_file())

        # Invalid player evidence fails validate cleanly with non-zero exit.
        (work / "player-evidence/player-actions.json").write_text("{bad")
        rc, _, err = self.run_helper("validate", str(work))
        self.assertEqual(rc, 2)
        self.assertIn("player_analytics failed", err)


if __name__ == "__main__":
    unittest.main()
