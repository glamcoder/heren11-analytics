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
                  for s in range(1, max(r["set"] for r in rows) + 1)]
        match.write_text(json.dumps({"match_id": "M1", "source_sha256": {"rallies.csv": rh},
                  "inputs": {"official_set_scores": scores}, "expected_rallies": sum(map(sum, scores)),
                  "logged_rallies": len(rows), "analytical_eligibility": {
            "score_flow": True, "season_rate_aggregation": rate_ok, "technical_observations": rate_ok}}))
        mh = hashlib.sha256(match.read_bytes()).hexdigest()
        anchors.write_text(json.dumps({"schema_version": "pilot-0.2", "match_id": "M1",
                        "source_sha256": {"rallies.csv": rh, "match.json": mh}, "sets": sets or {}}))
        out = self.dir / f"{name}.json"
        rp.main(["--rallies", str(rp_csv), "--anchors", str(anchors), "--match-json", str(match), "--out", str(out)])
        return json.loads(out.read_text()), out

    @staticmethod
    def fs(team="us"):
        return {"team": team, "source": "observed" if team != "unknown" else "unknown",
                "evidence": {"video_id": "synthetic", "time": 1, "basis": "visible_first_serve", "confidence": "high"} if team != "unknown" else None}

    @staticmethod
    def start(label="R1"):
        return {"label": label, "source": "observed" if label != "unknown" else "unknown",
                "evidence": {"video_id": "synthetic", "time": 1, "basis": "visible_formation", "confidence": "high"} if label != "unknown" else None}

    @staticmethod
    def cp(rally, label, **kw):
        return dict({"rally": rally, "label": label, "source": "observed",
                     "evidence": {"video_id": "synthetic", "time": 1, "basis": "visible_zone_one", "confidence": "high"}}, **kw)

    @staticmethod
    def seq(report, s="1"):
        return [(r[1], r[2], r[3]) for r in report["sets"][s]["rows"]]


class Derivation(Base):
    def test_derivation_observed_chronology_gaps_and_conflicts(self):
        self.run_pilot(make_rows("utu", first="them"), {"1": {"first_server": self.fs("them"), "start_rotation": self.start()}})
        r, a, m = (self.dir / f for f in ("rallies.csv", "anchors.json", "match.json"))
        match = json.loads(m.read_text())
        match["inputs"]["official_set_scores"] = [[1, 1]]
        match["observed_set_scores"] = match["inputs"]["observed_set_scores"] = [[2, 1]]
        m.write_text(json.dumps(match))
        anchors = json.loads(a.read_text())
        anchors["source_sha256"]["match.json"] = hashlib.sha256(m.read_bytes()).hexdigest()
        a.write_text(json.dumps(anchors))
        result = rp.build(r, a, m)
        self.assertEqual((result["coverage"]["official_rallies"], [x[1] for x in result["sets"]["1"]["rows"]]),
                         (3, ["them", "us", "them"]))

        rep, _ = self.run_pilot(make_rows("uttuu"), {"1": {"first_server": self.fs("us"), "start_rotation": self.start("R1")}})
        self.assertEqual(self.seq(rep), [
            ("us", "R1", "observed"), ("us", "R1", "inferred"), ("them", "R1", "inferred"),
            ("them", "R1", "inferred"), ("us", "R2", "inferred")])
        rep, _ = self.run_pilot(make_rows("uuu", first="them"), {"1": {"first_server": self.fs("them"), "start_rotation": self.start("R6")}})
        self.assertEqual([x[2] for x in rep["sets"]["1"]["rows"]], ["R6", "R1", "R1"])
        rep, _ = self.run_pilot(make_rows("tuuu", first="us"), {"1": {"first_server": self.fs("us"), "checkpoints": [self.cp(3, "R2")]}}, name="b")
        self.assertEqual([s[1] for s in self.seq(rep)], ["R1", "R1", "R2", "R2"])

        rep, _ = self.run_pilot(make_rows("uuuuuu", first="them", drop=(4,)),
                                {"1": {"first_server": self.fs("them"), "start_rotation": self.start("R1")}})
        self.assertEqual([x[3] for x in rep["sets"]["1"]["rows"]], ["observed", "inferred", "inferred", "unknown", "unknown"])
        rep, _ = self.run_pilot(make_rows("uuuu", first="them"), {"1": {
            "first_server": self.fs("them"), "start_rotation": self.start("R1"), "checkpoints": [self.cp(3, "R5")]}})
        self.assertEqual(rep["sets"]["1"]["coverage"]["known"], 0)
        rep, _ = self.run_pilot(make_rows("uuu", first="us", csv_serving={2: "them"}),
                                {"1": {"first_server": self.fs("us"), "start_rotation": self.start("R1")}})
        self.assertEqual(rep["coverage"]["eligible_rallies"], 0)


class Metrics(Base):
    def test_thresholds_suppression_and_anchor_privacy(self):
        anc = {"1": {"first_server": self.fs("them"), "start_rotation": self.start("R1")}}
        pr = self.run_pilot(make_rows("uuutt", first="them"), anc)[0]["per_rotation"]
        self.assertEqual((pr["R1"]["receive_attempts"], pr["R1"]["receive_small_sample"], pr["R1"]["receive_rate"]), (1, True, None))
        r1 = self.run_pilot(make_rows("tttttu", first="them"), anc)[0]["per_rotation"]["R1"]
        self.assertEqual((r1["receive_attempts"], r1["receive_small_sample"], r1["receive_rate"]), (6, False, round(1 / 6, 4)))

        rep, _ = self.run_pilot(make_rows("tttttu", first="them"), anc, rate_ok=False)
        self.assertEqual((rep["eligibility"]["rates_allowed"], rep["per_rotation"]["R1"]), (False, None))

        r, a, m = (self.dir / f for f in ("rallies.csv", "anchors.json", "match.json"))
        match = json.loads(m.read_text())
        match["analytical_eligibility"]["season_rate_aggregation"] = True
        for restriction in ({"effective_rate_eligibility": False},
                            {"reconciliation": {"state": "pending_review", "reasons": ["overlay_conflict"]}}):
            m.write_text(json.dumps({**match, **restriction}))
            rep = rp.build(r, a, m, bind=True)
            self.assertEqual((rep["eligibility"]["rates_allowed"], rep["per_rotation"]["R1"]), (False, None))

        rows = make_rows("uuut", first="us")
        for row, outcome, actor, conf in zip(rows, ("ace", "kill", "ace", "serve_error"), ("us", "us", "us", "us"), ("high", "medium", "low", "high")):
            row.update(review_status="reviewed", outcome=outcome, actor=actor, outcome_confidence=conf)
        sr = self.run_pilot(rows, {"1": {"first_server": self.fs(), "start_rotation": self.start()}})[0]["per_rotation"]["R1"]
        self.assertEqual((sr["serve_reviewed"], sr["serve_outcome_classified"], sr["serve_aces"], sr["serve_errors"]), (4, 3, 1, 1))

        original = r.read_bytes()
        r.write_bytes(original + b"\n")
        with self.assertRaisesRegex(ValueError, "match CSV source hash"):
            rp.build(r, a, m)
        r.write_bytes(original)
        d = json.loads(a.read_text()); d["source_sha256"]["match.json"] = "0" * 64; a.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError, "anchor source hash"):
            rp.build(r, a, m)

        for bad in (
            {"1": {"first_server": self.fs(), "extra": 1}},
            {"1": {"checkpoints": [dict(self.cp(1, "R1"), name="x")]}},
            {"1": {"checkpoints": [dict(self.cp(1, "R1"), evidence="server #123 at zone 1")]}},
            {"1": {"first_server": dict(self.fs(), evidence="# 7 served")}},
            {"1": {"start_rotation": self.start("R7")}},
            {"1": {"checkpoints": [self.cp(1, "R1"), self.cp(1, "R2")]}},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.run_pilot(make_rows("uuu"), bad)


if __name__ == "__main__":
    unittest.main()
