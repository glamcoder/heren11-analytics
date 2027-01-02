import argparse
import unittest
from gemini_youtube_analysis import (
    SCHEMA, timestamp, windows, validate_candidate, merge_chunks, retry_delay,
)

def empty():
    return {key: [] for key in SCHEMA["required"]}

def contact(t):
    return dict(timestamp=t, team="near", jersey_number=None, action="serve",
                outcome="continued_play", identity_source="unknown",
                identity_confidence="unknown", action_confidence="high",
                outcome_confidence="medium", reception_quality=None,
                attack_outcome=None, identity_anchor_time=None)

class GeminiRunnerTests(unittest.TestCase):
    def test_timestamps(self):
        self.assertEqual(timestamp("24:40"), 1480)
        self.assertEqual(timestamp("1:02:03.5"), 3723.5)
        for bad in ("nan", "-1", "invalid", "1:2:3:4"):
            with self.assertRaises(argparse.ArgumentTypeError):
                timestamp(bad)

    def test_retry_backoff(self):
        self.assertEqual([retry_delay(i, 15, 120) for i in range(5)],
                         [15, 30, 60, 120, 120])
        self.assertEqual(retry_delay(0, 0, 120), 0)

    def test_windows(self):
        self.assertEqual(list(windows(1480, 1660, 70)),
                         [(1480, 1550), (1550, 1620), (1620, 1660)])

    def test_contacts_without_rally(self):
        data = empty()
        data["ball_contacts"] = [contact(5)]
        self.assertEqual(validate_candidate(data, 0, 10), data)
        with self.assertRaises(ValueError):
            validate_candidate(data, 6, 10)
        data["ball_contacts"][0]["jersey_number"] = "23"
        with self.assertRaises(ValueError):
            validate_candidate(data)

    def test_overlap(self):
        first, second = empty(), empty()
        first["ball_contacts"] = [contact(8), contact(10)]
        second["ball_contacts"] = [contact(8), contact(10)]
        chunks = [dict(core_start=0, core_end=10, candidate=first),
                  dict(core_start=10, core_end=20, candidate=second)]
        merged = merge_chunks(chunks)
        self.assertEqual([x["timestamp"] for x in merged["ball_contacts"]], [8, 10])
        self.assertEqual(len(merged["overlap_evidence"]), 2)
        self.assertEqual(merge_chunks(chunks), merged)

if __name__ == "__main__":
    unittest.main()
