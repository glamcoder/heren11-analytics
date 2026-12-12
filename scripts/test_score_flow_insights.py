import unittest
from score_flow_insights import insights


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
