import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import rotation_pilot as rp
from analyze_recordings import FIELDS_V11


def make_rows(winners, first="us", drop=(), s=1, csv_serving=None):
    """Synthetic rows for one set: winners is a string of u/t per rally."""
    rows, us, them, server = [], 0, 0, first
    for n, w in enumerate(winners, 1):
        win = "us" if w == "u" else "them"
        nu, nt = us + (win == "us"), them + (win == "them")
        if n not in drop:
            row = dict.fromkeys(FIELDS_V11, "unknown")
            row.update({"set": s, "rally": n, "score_us_before": us, "score_them_before": them,
                        "score_us_after": nu, "score_them_after": nt,
                        "serving": csv_serving.get(n, server) if csv_serving else server, "winner": win, "video_id": "synthetic"})
            rows.append(row)
        us, them, server = nu, nt, win
    return rows


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def run_pilot(self, rows, sets=None, rate_ok=True, name="out"):
        rp_csv = self.dir / "rallies.csv"
        with open(rp_csv, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS_V11)
            w.writeheader()
            w.writerows(rows)
        anchors = self.dir / "anchors.json"
        match = self.dir / "match.json"
        rh = hashlib.sha256(rp_csv.read_bytes()).hexdigest()
        scores = [[max((r["score_us_after"] for r in rows if r["set"] == s), default=0),
                   max((r["score_them_after"] for r in rows if r["set"] == s), default=0)]
                  for s in range(1, max(r["set"] for r in rows)+1)]
        match.write_text(json.dumps({"match_id": "M1", "source_sha256":{"rallies.csv":rh},
                  "inputs":{"official_set_scores":scores}, "expected_rallies":sum(map(sum,scores)),
                  "logged_rallies":len(rows), "analytical_eligibility": {
            "score_flow": True, "season_rate_aggregation": rate_ok, "technical_observations": rate_ok}}))
        mh = hashlib.sha256(match.read_bytes()).hexdigest()
        anchors.write_text(json.dumps({"schema_version": "pilot-0.2", "match_id": "M1",
                        "source_sha256":{"rallies.csv":rh,"match.json":mh}, "sets": sets or {}}))
        out = self.dir / f"{name}.json"
        rp.main(["--rallies", str(rp_csv), "--anchors", str(anchors), "--match-json", str(match), "--out", str(out)])
        return json.loads(out.read_text()), out

    @staticmethod
    def fs(team="us"):
        return {"team": team, "source": "observed" if team != "unknown" else "unknown", "evidence": {"video_id":"synthetic","time":1,"basis":"visible_first_serve","confidence":"high"} if team != "unknown" else None}

    @staticmethod
    def start(label="R1"):
        return {"label": label, "source": "observed" if label != "unknown" else "unknown", "evidence": {"video_id":"synthetic","time":1,"basis":"visible_formation","confidence":"high"} if label != "unknown" else None}

    @staticmethod
    def cp(rally, label, **kw):
        return dict({"rally": rally, "label": label, "source": "observed", "evidence": {"video_id":"synthetic","time":1,"basis":"visible_zone_one","confidence":"high"}}, **kw)

    @staticmethod
    def seq(report, s="1"):
        return [(r[1], r[2], r[3]) for r in report["sets"][s]["rows"]]


class Derivation(Base):
    def test_observed_chronology_controls_rotation_bounds(self):
        self.run_pilot(make_rows("utu", first="them"), {"1": {
            "first_server":self.fs("them"),"start_rotation":self.start()}})
        r,a,m=(self.dir/f for f in ("rallies.csv","anchors.json","match.json"))
        match=json.loads(m.read_text())
        match["inputs"]["official_set_scores"]=[[1,1]]
        match["observed_set_scores"]=[[2,1]]
        match["inputs"]["observed_set_scores"]=[[2,1]]
        m.write_text(json.dumps(match))
        anchors=json.loads(a.read_text())
        anchors["source_sha256"]["match.json"]=hashlib.sha256(m.read_bytes()).hexdigest()
        a.write_text(json.dumps(anchors))
        result=rp.build(r,a,m)
        self.assertEqual(result["coverage"]["official_rallies"],3)
        self.assertEqual(result["sets"]["1"]["coverage"]["official_rallies"],3)
        self.assertEqual([x[1] for x in result["sets"]["1"]["rows"]],["them","us","them"])

    def test_rotation_advances_only_on_sideout(self):
        # us serve; u (serve point), t (lost serve), t (them serve point), u (sideout), u (serve point)
        rep, _ = self.run_pilot(make_rows("uttuu"), {"1": {"first_server": self.fs("us"), "start_rotation": self.start("R1")}})
        self.assertEqual(self.seq(rep), [
            ("us", "R1", "observed"), ("us", "R1", "inferred"), ("them", "R1", "inferred"),
            ("them", "R1", "inferred"), ("us", "R2", "inferred")])

    def test_wrap_and_nonstandard_start(self):
        # start R3 receiving; sideouts at rallies 1,2... them serve first: u u u u (alternating sideout then serve)
        rows = make_rows("ututuuuu", first="them")
        rep, _ = self.run_pilot(rows, {"1": {"first_server": self.fs("them"), "start_rotation": self.start("R3")}})
        labels = [r[2] for r in rep["sets"]["1"]["rows"]]
        # R3 -> sideout (r1 them serves, we win) R4 -> r2 we serve, lose -> r3 them serve we win R5 -> r4 lose -> r5 win R6 -> r6 us serve win -> r7 -> r8
        self.assertEqual(labels, ["R3", "R4", "R4", "R5", "R5", "R6", "R6", "R6"])
        rep, _ = self.run_pilot(make_rows("uuu", first="them"), {"1": {"first_server": self.fs("them"), "start_rotation": self.start("R6")}})
        self.assertEqual([r[2] for r in rep["sets"]["1"]["rows"]], ["R6", "R1", "R1"])

    def test_first_serve_unknown_with_backward_fill(self):
        # first server unknown: only rally 1 serving unknown; checkpoint at 3 with R2.
        rows = make_rows("tuuu", first="us")  # r1 us serve lost, r2 them serve we win (sideout), r3 us serve
        rep, _ = self.run_pilot(rows, {"1": {"first_server": self.fs("unknown"), "checkpoints": [self.cp(3, "R2")]}})
        seq = self.seq(rep)
        # rally 1 serving unknown blocks backward fill
        self.assertEqual([s[1:] for s in seq[:2]], [("unknown", "unknown"), ("unknown", "unknown")])
        self.assertEqual(seq[2], ("us", "R2", "observed"))
        self.assertEqual(seq[3], ("us", "R2", "inferred"))
        # known first server: backward fill R2 <- R1 (rally 2 was a sideout)
        rep, _ = self.run_pilot(rows, {"1": {"first_server": self.fs("us"), "checkpoints": [self.cp(3, "R2")]}}, name="b")
        self.assertEqual([s[1] for s in self.seq(rep)], ["R1", "R1", "R2", "R2"])
        self.assertEqual([s[2] for s in self.seq(rep)], ["inferred", "inferred", "observed", "inferred"])

    def test_backward_fill_with_serving_checkpoint(self):
        rows = make_rows("tuu", first="us")
        rep, _ = self.run_pilot(rows, {"1": {"first_server": self.fs("unknown"), "checkpoints": [self.cp(2, "R2", serving="them")]}})
        self.assertEqual([r[2] for r in rep["sets"]["1"]["rows"]], ["unknown", "R2", "R3"])

    def test_gap_resets_state(self):
        rows = make_rows("uuuuuu", first="them", drop=(4,))
        rep, _ = self.run_pilot(rows, {"1": {"first_server": self.fs("them"), "start_rotation": self.start("R1")}})
        cov = rep["sets"]["1"]["coverage"]
        self.assertEqual(cov["discontinuities"], [5])
        self.assertEqual([r[3] for r in rep["sets"]["1"]["rows"]],
                         ["observed", "inferred", "inferred", "unknown", "unknown"])
        # a checkpoint after the gap (with serving) re-anchors
        rep, _ = self.run_pilot(rows, {"1": {"first_server": self.fs("them"), "start_rotation": self.start("R1"),
                                              "checkpoints": [self.cp(5, "R4", serving="us")]}}, name="b")
        self.assertEqual([r[3] for r in rep["sets"]["1"]["rows"]],
                         ["observed", "inferred", "inferred", "observed", "inferred"])

    def test_conflicting_checkpoint_voids_set(self):
        rep, _ = self.run_pilot(make_rows("uuuu", first="them"), {"1": {
            "first_server": self.fs("them"), "start_rotation": self.start("R1"), "checkpoints": [self.cp(3, "R5")]}})
        st = rep["sets"]["1"]
        self.assertEqual(st["conflicts"], [{"kind": "rotation", "rally": 3, "expected": "R2", "observed": "R5"}])
        self.assertTrue(all(r[2] == "unknown" and r[3] == "unknown" for r in st["rows"]))
        self.assertEqual(st["coverage"]["known"], 0)
        self.assertEqual(rep["per_rotation"]["R1"]["receive_attempts"], 0)

    def test_substitution_not_modelled(self):
        # evidence mentioning a substitution has no effect on the derived state
        base = {"first_server": self.fs("us"), "start_rotation": self.start("R1")}
        a, _ = self.run_pilot(make_rows("uttuu"), {"1": base})
        sub = dict(base, checkpoints=[self.cp(3, "R1")])
        b, _ = self.run_pilot(make_rows("uttuu"), {"1": sub}, name="b")
        self.assertEqual([r[2] for r in a["sets"]["1"]["rows"]], [r[2] for r in b["sets"]["1"]["rows"]])

    def test_opponent_state_not_modelled(self):
        rep, _ = self.run_pilot(make_rows("uuuu", first="them"), {"1": {"first_server": self.fs("them"), "start_rotation": self.start("R1")}})
        text = json.dumps(rep).lower()
        self.assertNotIn("opponent", text)
        self.assertNotIn("them_rotation", text)
        for r in rep["sets"]["1"]["rows"]:
            self.assertEqual(len(r), 4)

    def test_csv_serving_mismatch_voids_set(self):
        rows = make_rows("uuu", first="us", csv_serving={2: "them"})
        rep, _ = self.run_pilot(rows, {"1": {"first_server": self.fs("us"), "start_rotation": self.start("R1")}})
        diag = rep["sets"]["1"]["serving_diagnostics"]
        self.assertEqual(diag["csv_mismatches"], [{"rally": 2, "derived": "us", "csv": "them"}])
        self.assertEqual(rep["sets"]["1"]["rows"][1][1], "unknown")
        self.assertEqual(rep["coverage"]["eligible_rallies"], 0)


class Metrics(Base):
    def anchors(self, **kw):
        return {"1": dict({"first_server": self.fs("them"), "start_rotation": self.start("R1")}, **kw)}

    def test_counts_and_small_sample(self):
        rep, _ = self.run_pilot(make_rows("uuutt", first="them"), self.anchors())
        pr = rep["per_rotation"]
        self.assertEqual((pr["R1"]["receive_attempts"], pr["R1"]["receive_won"]), (1, 1))
        self.assertEqual((pr["R2"]["serve_attempts"], pr["R2"]["serve_won"]), (3, 2))
        self.assertTrue(pr["R1"]["receive_small_sample"])
        self.assertIsNone(pr["R1"]["receive_rate"])
        self.assertEqual(rep["per_set_per_rotation"]["1"]["R2"]["serve_attempts"], 3)

    def test_rate_threshold(self):
        # 5 sideout attempts need 5 rallies in R1 receiving: we lose receive until the last, keep R1 for 5 rallies.
        rows = make_rows("tttttu", first="them")  # them serves & wins repeatedly: we receive 5 times, lose all
        rep, _ = self.run_pilot(rows, self.anchors())
        r1 = rep["per_rotation"]["R1"]
        self.assertEqual((r1["receive_attempts"], r1["receive_won"]), (6, 1))
        self.assertFalse(r1["receive_small_sample"])
        self.assertEqual(r1["receive_rate"], round(1 / 6, 4))

    def test_restricted_match_suppresses_performance(self):
        rows = make_rows("tttttu", first="them")
        rep, _ = self.run_pilot(rows, self.anchors(), rate_ok=False)
        self.assertFalse(rep["eligibility"]["rates_allowed"])
        r1 = rep["per_rotation"]["R1"]
        self.assertIsNone(r1)
        self.assertIsNone(rep["per_set_per_rotation"]["1"])

    def test_held_candidate_suppresses_rotation_rates(self):
        self.run_pilot(make_rows("tttttu", first="them"), self.anchors())
        r, a, m = (self.dir / f for f in ("rallies.csv", "anchors.json", "match.json"))
        match = json.loads(m.read_text())
        self.assertTrue(match["analytical_eligibility"]["season_rate_aggregation"])
        for restriction in ({"effective_rate_eligibility": False},
                            {"reconciliation": {"state": "pending_review", "reasons": ["overlay_conflict"]}}):
            with self.subTest(restriction=restriction):
                m.write_text(json.dumps({**match, **restriction}))
                rep = rp.build(r, a, m, bind=True)
                self.assertFalse(rep["eligibility"]["rates_allowed"])
                self.assertIsNone(rep["per_rotation"]["R1"])
                self.assertIsNone(rep["per_set_per_rotation"]["1"])
                self.assertIsNone(rep["coverage"]["eligible_rallies"])
                self.assertGreater(rep["coverage"]["known_rotation"], 0)

    def test_determinism(self):
        sets = self.anchors()
        _, out1 = self.run_pilot(make_rows("tttttu", first="them"), sets, name="a")
        b1 = out1.read_bytes()
        _, out2 = self.run_pilot(make_rows("tttttu", first="them"), sets, name="b")
        self.assertEqual(b1, out2.read_bytes())


class Validation(Base):
    def test_serve_classified_scope(self):
        rows = make_rows("uuut", first="us")
        for r, outcome, actor, conf in zip(rows, ("ace","kill","ace","serve_error"), ("us","us","us","us"), ("high","medium","low","high")):
            r.update(review_status="reviewed",outcome=outcome,actor=actor,outcome_confidence=conf)
        rep,_=self.run_pilot(rows, {"1":{"first_server":self.fs(),"start_rotation":self.start()}})
        r=rep["per_rotation"]["R1"]
        self.assertEqual((r["serve_reviewed"],r["serve_outcome_classified"],r["serve_aces"],r["serve_errors"]),(4,3,1,1))
        self.assertEqual((r["serve_classified_high"],r["serve_classified_medium"]),(2,1))

    def test_derived_checkpoint_not_observed(self):
        e=self.cp(1,"R1",source="derived",evidence={"video_id":"synthetic","time":1,"basis":"verified_service_order","confidence":"medium"})
        rep,_=self.run_pilot(make_rows("uuu"),{"1":{"first_server":self.fs(),"checkpoints":[e]}})
        self.assertEqual(rep["sets"]["1"]["coverage"]["observed"],0)
        self.assertEqual(rep["sets"]["1"]["coverage"]["inferred"],3)

    def test_csv_and_anchor_hashes(self):
        self.run_pilot(make_rows("uuu"),{"1":{"first_server":self.fs(),"start_rotation":self.start()}})
        r,a,m=(self.dir/f for f in ("rallies.csv","anchors.json","match.json"))
        original=r.read_bytes()
        r.write_bytes(original+b"\n")
        with self.assertRaisesRegex(ValueError,"match CSV source hash"):
            rp.build(r,a,m)
        r.write_bytes(original)
        d=json.loads(a.read_text())
        d["source_sha256"]["match.json"]="0"*64
        a.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,"anchor source hash"):
            rp.build(r,a,m)


    def reject(self, sets, rows=None):
        with self.assertRaises(ValueError):
            self.run_pilot(rows or make_rows("uuu"), sets)

    def test_unknown_keys(self):
        self.reject({"1": {"first_server": self.fs(), "extra": 1}})
        self.reject({"1": {"first_server": dict(self.fs(), player="x")}})
        self.reject({"1": {"checkpoints": [dict(self.cp(1, "R1"), name="x")]}})

    def test_player_number_in_evidence(self):
        self.reject({"1": {"checkpoints": [dict(self.cp(1, "R1"), evidence="server #123 at zone 1")]}})
        self.reject({"1": {"first_server": dict(self.fs(), evidence="# 7 served")}})

    def test_bad_label_and_rally(self):
        self.reject({"1": {"start_rotation": self.start("R7")}})
        self.reject({"1": {"checkpoints": [self.cp(2, "S1")]}})
        self.reject({"1": {"checkpoints": [self.cp(99, "R1")]}})
        self.reject({"1": {"checkpoints": [self.cp(1, "R1"), self.cp(1, "R2")]}})
        self.reject({"2": {}})


if __name__ == "__main__":
    unittest.main()
