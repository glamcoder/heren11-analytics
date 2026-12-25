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


class CleanTest(unittest.TestCase):
    def test_keeps_what_is_valid_and_names_the_rest(self):
        details, dropped = rd.clean({
            "serve": {"type": "float", "zone": 7}, "received": "great", "smell": 1, "all_attacks": True,
            "end": {"touches": True, "type": "tip", "dig": {"player": 5, "grade": "controlled", "x": 1}},
            "attacks": [{"side": "us", "player": "7"}, {"type": "spike"}, "no"]})
        self.assertEqual(details, {"serve": {"type": "float"}, "end": {"type": "tip", "dig": {"player": 5, "grade": "controlled"}},
                                   "attacks": [{"side": "us"}]})  # a row is missing, so no longer all of them
        self.assertEqual(set(dropped), {"serve.zone", "received", "smell", "end.touches", "end.dig.x", "attacks[0].player",
                                        "attacks[1].side", "attacks[2]", "all_attacks"})
        for nothing in (None, {}, [], "x", {"serve": {}}, {"all_attacks": False}):
            self.assertIsNone(rd.clean(nothing)[0])

    def test_bad_details_never_cost_a_tag(self):
        for details in (["x"], {"attacks": [{}] * 99}, {"end": {"setter": -1}}):
            ev = tc.with_clean_details(tc.validate_event(tag("kill", player=7, details=details)))
            self.assertEqual((ev["player"], "details" in ev), (7, False))


class ContactsTest(unittest.TestCase):
    def test_a_long_rally_in_order(self):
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
        self.assertEqual((acts[0]["serve_type"], acts[0]["target_zone"], acts[5]["cover"]), ("force", 5, True))
        self.assertEqual([a["attack_phase"] for a in acts if a["skill"] == "attack"], ["first"] + ["transition"] * 3)
        times = [a["time"] for a in acts]
        self.assertEqual((times[0], times[-1], times), (90.0, 99.0, sorted(times)))

    def test_measured_attack_times(self):
        def times(attacks, end=None, **marks):
            acts = tc.rally_actions(row(), tag("kill", player=7, **marks, details={
                "attacks": [{"side": side, **({} if t is None else {"t": t})} for side, t in attacks], "end": {} if end is None else {"t": end}}))
            self.assertEqual([a["time"] for a in acts], sorted(a["time"] for a in acts))
            return [a["time"] for a in acts if a["skill"] == "attack"]
        self.assertEqual(times([("them", 92.5), ("us", 94)], 98.1), [92.5, 94.0, 98.1])
        self.assertEqual(times([("them", 92.5), ("us", 94)]), [92.5, 94.0, 99.0])  # without its own time: the end of the rally
        self.assertEqual(times([("them", 93), ("us", None), ("them", 97)]), [93.0, 95.0, 97.0, 99.0])
        # Outside the rally, or before the attack before it: as if there was no time.
        self.assertEqual(times([("them", 20), ("us", 95), ("them", 94)], 500), times([("them", None), ("us", 95), ("them", None)]))
        self.assertEqual(times([("them", 80), ("us", 95)], t_serve=None)[1:], [95.0, 99.0])
        self.assertEqual(tc.rally_actions(row(), tag("kill", player=7, t_serve=None, t_end=None, details={"attacks": [{"side": "them", "t": 5}]})), [])

    def test_an_attack_time_inside_a_replay_is_left_out(self):
        details = {"attacks": [{"side": "us", "t": 91}, {"side": "them", "t": 94}], "end": {"t": 97}}
        self.assertEqual(rd.measured(details, 90, 99, [(93, 95), (96, 97)]), {"attacks": [{"side": "us", "t": 91}, {"side": "them"}], "end": {}})
        self.assertEqual(details["end"], {"t": 97}, "the tag itself is not modified")
        # Without a serve mark: nothing before a replay that ended before this rally did.
        self.assertEqual(rd.measured({"attacks": [{"side": "us", "t": 80}], "end": {"t": 97}}, None, 99, [(85, 90), (200, 210)]),
                         {"attacks": [{"side": "us"}], "end": {"t": 97}})

    def test_our_graded_pass_keeps_the_attack_times(self):
        details = {"attacks": [{"side": "us", "t": 92}, {"side": "them", "t": 95}], "end": {"t": 98}}
        ev = tag("kill", player=7, t_serve=None, reception={"player": 9, "grade": "positive"}, details=details)
        self.assertEqual([(a["skill"], a["time"]) for a in tc.rally_actions(row(serving="them"), ev)],
                         [("reception", 92.0), ("attack", 92.0), ("attack", 95.0), ("attack", 98.0)])
        # A pass that a video analysis timed keeps its time.
        old = recorded(("us", "reception", 9, "positive"))
        self.assertEqual(tc.rally_actions(row(serving="them"), dict(ev, details=None), old)[0]["time"], 91.0)
        # Without any time the pass still stands at the end of the rally.
        self.assertEqual([a["time"] for a in tc.rally_actions(row(serving="them"), dict(ev, details=None))], [99.0, 99.0])

    def test_an_attack_time_is_a_number_of_seconds(self):
        details, dropped = rd.clean({"attacks": [{"side": "us", "t": t} for t in (0, 12.5, -1, "5", True, float("nan"), float("inf"))], "end": {"t": 3}})
        self.assertEqual(details, {"attacks": [{"side": "us", "t": 0}, {"side": "us", "t": 12.5}, *[{"side": "us"}] * 5], "end": {"t": 3}})
        self.assertEqual(len(dropped), 5)

    def test_nothing_changes_without_details(self):
        self.assertEqual(brief(tc.rally_actions(row(), tag("kill", player=7, server=2))),
                         [("us", "serve", 2, "in_play"), ("us", "attack", 7, "kill")])

    def test_serve_details_record_the_serve_without_a_mark(self):
        acts = tc.rally_actions(row(), tag("kill", player=7, server=2, t_serve=None, details={"serve": {"zone": 1}, "received": "overpass"}))
        self.assertEqual(brief(acts)[:2], [("us", "serve", 2, "in_play"), ("them", "reception", None, "difficult")])
        self.assertTrue(acts[1]["overpass"])

    def test_errors_and_lost_defence(self):
        acts = tc.rally_actions(row(winner="them"), tag("attack_error", player=7, details={"end": {"miss": "net", "undefended": True}}))
        self.assertEqual((acts[-1]["miss"], "undefended" in acts[-1]), ("net", False))
        acts = tc.rally_actions(row(winner="them"), tag("kill", details={"end": {"dig": {"player": 5}, "block_touch": {"player": 3}}}))
        self.assertEqual(brief(acts), [("them", "attack", None, "kill"), ("us", "block", 3, "touch"), ("us", "dig", 5, "error")])
        acts = tc.rally_actions(row(winner="them"), tag("kill", details={"end": {"undefended": True}}))
        self.assertTrue(acts[0]["undefended"])
        acts = tc.rally_actions(row(winner="them"), tag("serve_error", player=2, details={"serve": {"miss": "out", "zone": 3}}))
        self.assertEqual((acts[0]["miss"], "target_zone" in acts[0]), ("out", False))

    def test_only_a_complete_list_makes_attack_coverage_complete(self):
        for complete in (True, False):
            ev = tag("kill", player=7, details={"attacks": [{"side": "them"}], "all_attacks": complete})
            cov = tc.coverage_for(tc.rally_actions(row(), ev), "us", ev["details"])
            self.assertEqual(cov["attack"], "complete" if complete else "partial")

    def test_read_back(self):
        details = {"serve": {"type": "float", "zone": 2}, "received": "difficult", "end": {"type": "spike", "from": "right", "touches": 3, "setter": 2},
                   "attacks": [{"side": "them", "type": "tip", "touches": 2, "dig": {"player": 9, "grade": "controlled"}}]}
        acts = tc.rally_actions(row(), tag("kill", player=7, server=1, details=details))
        self.assertEqual(rd.read_back(acts, True), details)


class MergeTest(unittest.TestCase):
    OLD = recorded(("us", "serve", 2, "in_play"), ("them", "reception", None, "positive"), ("them", "attack", None, "continued"),
                   ("us", "dig", 5, "controlled"), ("us", "set", 2, "playable", {"set_destination": 7}), ("us", "attack", 7, None))

    def test_a_short_tag_completes_a_detailed_record(self):
        acts = tc.rally_actions(row(), tag("kill", player=8, server=2, details={"end": {"type": "tip"}}), self.OLD)
        self.assertEqual(brief(acts), [*brief(self.OLD)[:-1], ("us", "attack", 8, "kill")])
        self.assertEqual((acts[-1]["attack_type"], acts[-1]["tagged"], "tagged" in acts[2]), ("tip", "filled", False))
        self.assertEqual(acts[2]["confidence"], "high")

    def test_another_ending_leaves_no_second_one(self):
        old = [*self.OLD[:-1], dict(self.OLD[-1], outcome="kill")]
        acts = tc.rally_actions(row(winner="them"), tag("kill", server=2), old)
        self.assertEqual(brief(acts)[-2:], [("us", "attack", 7, "continued"), ("them", "attack", None, "kill")])

    def test_listed_attacks_replace_the_recorded_ones(self):
        acts = tc.rally_actions(row(), tag("kill", player=7, details={"attacks": [{"side": "them", "type": "tip"}]}), self.OLD)
        self.assertEqual([a["skill"] for a in acts], ["serve", "reception", "attack", "set", "attack"])
        self.assertEqual(acts[2]["attack_type"], "tip")

    def test_tagging_again_replaces_the_earlier_tag_only(self):
        first = tc.rally_actions(row(), tag("kill", player=7, details={"attacks": [{"side": "them"}] * 3}), self.OLD)
        again = tc.rally_actions(row(), tag("kill", player=7, details={"attacks": [{"side": "them"}]}), first)
        self.assertEqual(sum(a["side"] == "them" and a["skill"] == "attack" for a in again), 1)
        self.assertEqual(brief(again)[:2], brief(self.OLD)[:2])

    def test_a_corrected_tag_leaves_nothing_of_the_first_one(self):
        first = tc.rally_actions(row(), tag("kill", player=7, t_serve=None))
        self.assertEqual([a["tagged"] for a in first], ["new"])
        self.assertEqual(tc.rally_actions(row(), tag("net_fault", t_serve=None), first), [])
        # The same when the tag's list replaced everything that a video analysis had recorded.
        old = recorded(("them", "attack", None, "continued"), ("us", "dig", 5, "controlled"))
        listed = tc.rally_actions(row(), tag("kill", player=7, t_serve=None, details={"attacks": [{"side": "them"}]}), old)
        self.assertEqual({a["tagged"] for a in listed}, {"new"})

    def test_a_record_that_a_tag_only_confirms_says_so(self):
        old = recorded(("us", "serve", 2, "in_play"), ("them", "reception", None, "positive"))
        acts = tc.rally_actions(row(), tag("net_fault", t_serve=None), old)
        self.assertEqual((brief(acts), acts[0]["tagged"]), (brief(old), "filled"))

    def coverage(self, ev, record):
        return tc.coverage_for(tc.rally_actions(row(), ev, record["actions"]), "us", ev.get("details"), record)

    def test_complete_coverage_lasts_only_as_long_as_its_contacts(self):
        old = {"actions": self.OLD, "coverage": dict.fromkeys(tc.SKILLS, "complete")}
        self.assertEqual(self.coverage(tag("kill", player=7), old), old["coverage"])
        # A list that does not say it is complete replaces the recorded attacks, and the set and dig between them.
        cov = self.coverage(tag("kill", player=7, details={"attacks": [{"side": "them"}]}), old)
        self.assertEqual((cov["attack"], cov["dig"], cov["set"], cov["serve"]), ("partial", "partial", "complete", "complete"))
        cov = self.coverage(tag("kill", player=7, details={"attacks": [{"side": "them"}], "all_attacks": True}), old)
        self.assertEqual((cov["attack"], cov["dig"]), ("complete", "partial"))
        # One recorded attack, and a person who saw another before it.
        one = {"actions": recorded(("us", "attack", 7, None)), "coverage": old["coverage"]}
        self.assertEqual(self.coverage(tag("kill", player=7, details={"attacks": [{"side": "them"}]}), one)["attack"], "partial")

    def test_a_graded_reception_is_complete_when_the_log_does_not_say_who_served(self):
        acts = tc.rally_actions(row(serving="unknown"), tag("kill", player=7, reception={"player": 9, "grade": "positive"}))
        self.assertEqual(tc.coverage_for(acts, "unknown")["reception"], "complete")

    def test_taking_back_all_attacks_takes_back_complete_coverage(self):
        ev = tag("kill", player=7, details={"attacks": [{"side": "them"}], "all_attacks": True})
        acts = tc.rally_actions(row(), ev)
        first = {"actions": acts, "coverage": tc.coverage_for(acts, "us", ev["details"])}
        self.assertEqual(first["coverage"]["attack"], "complete")
        self.assertEqual(self.coverage(tag("kill", player=7), first)["attack"], "partial")

    def test_undefended_and_a_dig_never_stay_together(self):
        old = recorded(("them", "attack", None, "kill"), ("us", "block", 3, "touch"), ("us", "dig", 5, "error"))
        r = row(winner="them")
        acts = tc.rally_actions(r, tag("kill", details={"end": {"undefended": True}}), old)
        self.assertEqual(brief(acts), brief(old)[:2])  # a block touch says nothing about the defence behind it
        self.assertTrue(acts[0]["undefended"])
        # And the other way round: a tagged dig corrects a recorded "undefended".
        acts = tc.rally_actions(r, tag("kill", details={"end": {"dig": {"player": 5}}}), acts)
        self.assertEqual(brief(acts), brief(old))
        self.assertNotIn("undefended", acts[0])

    def test_a_named_server_corrects_the_recorded_one(self):
        acts = tc.rally_actions(row(), tag("net_fault", server=3, t_serve=None), self.OLD)
        self.assertEqual((acts[0]["actor"], acts[0]["time"]), (3, 91.0))


    def test_their_pass_straight_back_to_us(self):
        details = {"received": "overpass", "received_dig": {"player": 9, "grade": "controlled"}}
        ev = tag("kill", player=7, server=1, details=details)
        acts = tc.rally_actions(row(), ev)
        self.assertEqual(brief(acts), [("us", "serve", 1, "in_play"), ("them", "reception", None, "difficult"),
                                       ("us", "dig", 9, "controlled"), ("us", "attack", 7, "kill")])
        self.assertEqual({k: rd.read_back(acts, True)[k] for k in details}, details)
        # Over a recorded rally: the recorded dig is completed, and never moved behind later contacts.
        old = recorded(("us", "serve", 1, "in_play"), ("them", "reception", None, "difficult", {"overpass": True}), ("us", "dig", None, None),
                       ("us", "attack", 5, "continued"), ("them", "dig", None, None), ("us", "attack", None, None))
        again = tc.rally_actions(row(), ev, old)
        self.assertEqual([a["skill"] for a in again], [a["skill"] for a in old])
        self.assertEqual((again[2]["actor"], again[2]["tagged"]), (9, "filled"))
        # Recorded as a lost dig, but the rally went on.
        lost = [*old[:2], dict(old[2], actor=9, outcome="error")]
        ungraded = tag("kill", player=7, server=1, details={"received": "overpass", "received_dig": {"player": 9}})
        self.assertEqual(brief(tc.rally_actions(row(), ungraded, lost))[2:], [("us", "dig", 9, None), ("us", "attack", 7, "kill")])
        # It was a normal bad pass after all.
        fixed = tc.rally_actions(row(), tag("kill", player=7, server=1, details={"received": "difficult"}), acts)
        self.assertEqual(brief(fixed), [brief(acts)[0], brief(acts)[1], brief(acts)[3]])
        fixed = tc.rally_actions(row(), tag("kill", player=7, server=1, details={"received": "difficult"}), old)
        self.assertNotIn("overpass", fixed[1])
        # Only with a ball that came straight back, and only with a shirt from the roster.
        self.assertEqual(rd.clean({"received": "positive", "received_dig": {"player": 9}}), ({"received": "positive"}, ["received_dig"]))
        self.assertEqual(rd.usable(details, {7}, set())[0]["received_dig"], {"grade": "controlled"})


class PositionsTest(unittest.TestCase):
    def test_from_the_starting_six(self):
        six = {"set": 1, "zones": [1, 2, 3, 4, 5, 6], "setter": 1, "libero": 9, "libero_for": 3}
        sub = {"a": {"set": 1, "before_rally": 5, "out": 4, "in": 7}}
        first = {"1": "setter", "2": "outside", "3": "middle", "4": "opposite", "5": "outside", "6": "middle",
                 "7": "opposite", "9": "libero"}
        self.assertEqual(rd.positions_by_set({"1": six}, sub), {"1": first})
        # The libero replaces an outside: not the usual order, so only the libero is known.
        self.assertEqual(rd.positions_by_set({"1": dict(six, libero_for=2)}, {}), {"1": {"9": "libero"}})
        # The setter and the opposite change places in the second set.
        both = {"1": six, "2": dict(six, set=2, setter=4)}
        sets = rd.positions_by_set(both, sub)
        self.assertEqual((sets["1"], sets["2"]["1"], sets["2"]["4"], "7" in sets["2"]), (first, "opposite", "setter", False))
        # An older list for the whole match corrects a shirt in every set it played, but not one that changed
        # position. A choice for a set wins, and stays in that set.
        sets = rd.positions_by_set(both, sub, {"1": "setter", "2": "opposite", "7": "outside", "50": "middle"},
                                   {"2": {"2": "libero"}, "3": {"6": "outside"}})
        self.assertEqual((sets["2"]["1"], sets["1"]["2"], sets["2"]["2"], sets["1"]["7"], sets["3"]),
                         ("opposite", "opposite", "libero", "outside", {"6": "outside"}))
        self.assertNotIn("50", json.dumps(sets))

    def test_clean(self):
        self.assertEqual(rd.clean_positions({"36": "setter", "07": "libero", "x": "middle", "5": "keeper", "1234": "outside"}),
                         {"36": "setter", "7": "libero"})


if __name__ == "__main__":
    unittest.main()
