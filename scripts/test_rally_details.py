"""Optional rally details: cleaning, contacts, merging with earlier contacts, positions."""
import json
import unittest

import rally_details as rd
import tag_compile as tc
from test_tag_compile import row, tag


def brief(acts):
    return [(a["side"], a["skill"], a["actor"], a["outcome"]) for a in acts]


def recorded(*contacts):
    return [{"contact": i, "side": side, "skill": skill, "actor": actor, "outcome": outcome, "video_id": "part1",
             "time": 90.0 + i, "visibility": "full", "observation": "observed", "confidence": "high", **extra}
            for i, (side, skill, actor, outcome, extra) in enumerate(((*c, {})[:5] for c in contacts), 1)]


class RallyDetailsTest(unittest.TestCase):
    OLD = recorded(("us", "serve", 2, "in_play"), ("them", "reception", None, "positive"), ("them", "attack", None, "continued"),
                   ("us", "dig", 5, "controlled"), ("us", "set", 2, "playable", {"set_destination": 7}), ("us", "attack", 7, None))

    def test_ordered_contacts_merge_overpass_and_coverage(self):
        acts = tc.rally_actions(row(serving="them"), tag("kill", player=7, reception={"player": 9, "grade": "positive"}, details={
            "serve": {"type": "force", "zone": 5}, "all_attacks": True, "end": {"type": "tip", "setter": 2, "touches": 3},
            "attacks": [{"side": "us", "player": 4, "setter": 2, "touches": 3, "cover": {"player": 9}},
                        {"side": "us", "player": 4, "touches": 2},
                        {"side": "them", "type": "spike", "block_touch": {"player": 3}, "dig": {"player": 9, "grade": "difficult"}}]}))
        self.assertEqual(brief(acts), [
            ("them", "serve", None, "in_play"), ("us", "reception", 9, "positive"),
            ("us", "set", 2, None), ("us", "attack", 4, "continued"), ("them", "block", None, "touch"), ("us", "dig", 9, "controlled"),
            ("us", "attack", 4, "continued"),
            ("them", "attack", None, "continued"), ("us", "block", 3, "touch"), ("us", "dig", 9, "difficult"),
            ("us", "set", 2, None), ("us", "attack", 7, "kill")])
        self.assertEqual([a["attack_phase"] for a in acts if a["skill"] == "attack"], ["first"] + ["transition"] * 3)
        self.assertEqual([a["time"] for a in acts], sorted(a["time"] for a in acts))

        # Measured times and replay exclusion.
        self.assertEqual(rd.measured({"attacks": [{"side": "us", "t": 91}, {"side": "them", "t": 94}], "end": {"t": 97}},
                                     90, 99, [(93, 95), (96, 97)]),
                         {"attacks": [{"side": "us", "t": 91}, {"side": "them"}], "end": {}})

        # Read-back roundtrip and overpass dig.
        details = {"serve": {"type": "float", "zone": 2}, "received": "difficult", "end": {"type": "spike", "from": "right", "touches": 3, "setter": 2},
                   "attacks": [{"side": "them", "type": "tip", "touches": 2, "dig": {"player": 9, "grade": "controlled"}}]}
        self.assertEqual(rd.read_back(tc.rally_actions(row(), tag("kill", player=7, server=1, details=details)), True), details)
        ov_details = {"received": "overpass", "received_dig": {"player": 9, "grade": "controlled"}}
        ov_acts = tc.rally_actions(row(), tag("kill", player=7, server=1, details=ov_details))
        self.assertEqual(brief(ov_acts), [("us", "serve", 1, "in_play"), ("them", "reception", None, "difficult"),
                                          ("us", "dig", 9, "controlled"), ("us", "attack", 7, "kill")])
        self.assertEqual({k: rd.read_back(ov_acts, True)[k] for k in ov_details}, ov_details)

        # Coverage lasts only as long as its contacts; merge keeps earlier contacts.
        old = {"actions": self.OLD, "coverage": dict.fromkeys(tc.SKILLS, "complete")}
        cov = tc.coverage_for(tc.rally_actions(row(), tag("kill", player=7, details={"attacks": [{"side": "them"}]}), old["actions"]),
                              "us", {"attacks": [{"side": "them"}]}, old)
        self.assertEqual((cov["attack"], cov["dig"], cov["set"]), ("partial", "partial", "complete"))
        merged = tc.rally_actions(row(), tag("kill", player=8, server=2, details={"end": {"type": "tip"}}), self.OLD)
        self.assertEqual(brief(merged), [*brief(self.OLD)[:-1], ("us", "attack", 8, "kill")])

        # Undefended dig exclusion.
        old_dig = recorded(("them", "attack", None, "kill"), ("us", "block", 3, "touch"), ("us", "dig", 5, "error"))
        undef = tc.rally_actions(row(winner="them"), tag("kill", details={"end": {"undefended": True}}), old_dig)
        self.assertEqual((brief(undef), undef[0]["undefended"]), (brief(old_dig)[:2], True))

    def test_starting_six_positions_and_cleaning(self):
        details, dropped = rd.clean({
            "serve": {"type": "float", "zone": 7}, "received": "great", "smell": 1, "all_attacks": True,
            "end": {"touches": True, "type": "tip", "dig": {"player": 5, "grade": "controlled", "x": 1}},
            "attacks": [{"side": "us", "player": "7"}, {"type": "spike"}, "no"]})
        self.assertEqual(details, {"serve": {"type": "float"}, "end": {"type": "tip", "dig": {"player": 5, "grade": "controlled"}},
                                   "attacks": [{"side": "us"}]})
        self.assertEqual(set(dropped), {"serve.zone", "received", "smell", "end.touches", "end.dig.x", "attacks[0].player",
                                        "attacks[1].side", "attacks[2]", "all_attacks"})
        self.assertEqual(rd.clean_positions({"36": "setter", "07": "libero", "x": "middle", "5": "keeper", "1234": "outside"}),
                         {"36": "setter", "7": "libero"})
        ev = tc.with_clean_details(tc.validate_event(tag("kill", player=7, details={"attacks": [{}] * 99})))
        self.assertEqual((ev["player"], "details" in ev), (7, False))

        six = {"set": 1, "zones": [1, 2, 3, 4, 5, 6], "setter": 1, "libero": 9, "libero_for": 3}
        sub = {"a": {"set": 1, "before_rally": 5, "out": 4, "in": 7}}
        both = {"1": six, "2": dict(six, set=2, setter=4)}
        sets = rd.positions_by_set(both, sub, {"1": "setter", "2": "opposite", "7": "outside", "50": "middle"},
                                   {"2": {"2": "libero"}, "3": {"6": "outside"}})
        self.assertEqual((sets["2"]["1"], sets["1"]["2"], sets["2"]["2"], sets["1"]["7"], sets["3"]),
                         ("opposite", "opposite", "libero", "outside", {"6": "outside"}))
        self.assertNotIn("50", json.dumps(sets))


if __name__ == "__main__":
    unittest.main()
