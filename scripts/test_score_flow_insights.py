import unittest
import hashlib
import json
import tempfile
from pathlib import Path
from score_flow_insights import insights, scorecard_set


def rally(n, before, won, serving="them"):
    after = [before[0] + (1 if won else 0), before[1] + (0 if won else 1)]
    return {"rally": n, "before": before, "after": after, "serving": serving, "serving_source": "inferred", "review_status": "not_reviewed", "phase": "unknown"}


def match(eligible, timeline, missing=0, gaps=()):
    s = {"set": 1, "official_score": [25, 20], "logged_rallies": len(timeline), "missing_rallies": missing, "gaps": list(gaps), "score_timeline": timeline}
    m = {"match_id": "1", "opponent": "X", "match_date": "2026-01-01", "sets": [s],
         "analytical_eligibility": {"season_rate_aggregation": eligible, "technical_observations": eligible}}
    if eligible:
        m["sideout"] = {"won": 1, "attempts": 2}; m["breakpoint"] = {"won": 1, "attempts": 2}
    return m


class InsightTests(unittest.TestCase):
    def test_scorecard_fallback_keeps_conflicting_endpoint_and_video_separate(self):
        m = match(False, [rally(1, [0, 0], True)], missing=4, gaps=[[2, 5]])
        m.update(home=False, overlay_game_id=17, available_at="2026-01-02T00:00:00Z")
        m["sets"][0]["observed_score"] = [4, 1]
        card = {"number": 1, "history": "full", "score": [2, 4], "events": [
            {"type": "point", "team": "guest", "score": [0, 1], "offsetMs": 1},
            {"type": "point", "team": "guest", "score": [0, 2], "offsetMs": 2},
            {"type": "correction", "team": "guest", "score": [0, 1], "offsetMs": 3},
            {"type": "point", "team": "guest", "score": [0, 2], "offsetMs": 4},
            {"type": "point", "team": "guest", "score": [0, 3], "offsetMs": 5},
            {"type": "point", "team": "guest", "score": [0, 4], "offsetMs": 6},
            {"type": "point", "team": "home", "score": [1, 4], "offsetMs": 7},
            {"type": "point", "team": "home", "score": [2, 4], "offsetMs": 8},
        ]}
        game = {"id": 17, "status": "finished", "end": "2026-01-01T22:00:00Z", "sets": [card]}
        with tempfile.TemporaryDirectory() as d:
            raw = json.dumps(game).encode()
            path = Path(d) / "game-17.json"
            path.write_bytes(raw)
            m["inputs"] = {"overlay_sha256": hashlib.sha256(raw).hexdigest()}
            refs = {}
            result = insights(m, overlay_dir=d, inputs=refs)
            s = result["sets"][0]
            self.assertEqual(s["logged"], 1)
            self.assertEqual(s["expected"], 5)
            self.assertEqual(s["gaps"], [[2, 5]])
            self.assertEqual(s["display_source"], "scorecard_api")
            self.assertEqual(s["scorecard"]["scorecard_final"], [4, 2])
            self.assertTrue(s["scorecard"]["endpoint_conflict"])
            self.assertEqual(s["scorecard"]["corrections"], 1)
            self.assertEqual(s["scorecard"]["timeline"][2]["type"], "correction")
            self.assertEqual(s["scorecard"]["runs"][0]["length"], 4)
            self.assertNotIn("by_score_phase", result)
            self.assertEqual(refs["data/overlay/game-17.json"], m["inputs"]["overlay_sha256"])
            m["sets"][0]["missing_rallies"] = 0
            self.assertNotIn("scorecard", insights(m, overlay_dir=d)["sets"][0])
            m["sets"][0]["missing_rallies"] = 4
            path.write_bytes(raw + b" ")
            self.assertNotIn("scorecard", insights(m, overlay_dir=d)["sets"][0])

    def test_invalid_or_nonlocal_scorecard_corrections(self):
        card = {"history": "full", "score": [1, 1], "events": [
            {"type": "point", "team": "home", "score": [1, 0], "offsetMs": 1},
            {"type": "point", "team": "home", "score": [2, 0], "offsetMs": 2},
            {"type": "point", "team": "guest", "score": [2, 1], "offsetMs": 3},
            {"type": "correction", "team": "home", "score": [1, 1], "offsetMs": 4}]}
        result = scorecard_set(card, True, [1, 1])
        self.assertIsNone(result["runs"])
        self.assertFalse(result["corrections_resolved"])
        card["score"] = [2, 1]
        with self.assertRaisesRegex(ValueError, "endpoint"):
            scorecard_set(card, True, [1, 1])

    def test_reviewed_observed_endpoint_is_distinct(self):
        m = match(False, [rally(1, [0, 0], True)])
        m["sets"][0]["observed_score"] = [25, 21]
        result = insights(m)["sets"][0]
        self.assertEqual(result["official_score"], [25, 20])
        self.assertEqual(result["observed_score"], [25, 21])

    def test_runs_do_not_bridge_gaps(self):
        tl = [rally(1, [0, 0], False), rally(2, [0, 1], False)]
        tl += [rally(5, [1, 3], False), rally(6, [1, 4], False)]  # rallies 3-4 unvalidated
        out = insights(match(False, tl, missing=2, gaps=[[3, 4]]))
        self.assertEqual(out["sets"][0]["runs"], [])
        self.assertEqual(out["sets"][0]["segments"], [[1, 2], [5, 6]])

    def test_restricted_match_has_no_rates(self):
        tl = [rally(i + 1, [0, i], False) for i in range(4)]
        out = insights(match(False, tl))
        self.assertNotIn("by_score_phase", out)
        self.assertNotIn("by_score_phase", out["sets"][0])
        self.assertEqual(out["sets"][0]["runs"][0]["length"], 4)

    def test_eligible_serve_turns(self):
        tl = [rally(1, [0, 0], False, "them"), rally(2, [0, 1], False, "them"), rally(3, [0, 2], True, "them"), rally(4, [1, 2], True, "us")]
        out = insights(match(True, tl))
        turns = out["sets"][0]["opponent_serve_turns"]
        self.assertEqual((turns["count"], turns["scored_2plus"], turns["max"]), (1, 1, 2))
        self.assertEqual(out["opponent_sideout_implied"], {"won": 1, "attempts": 2, "rate": 0.5})


if __name__ == "__main__":
    unittest.main()
