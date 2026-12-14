import unittest
from gemini_youtube_analysis import timestamp, windows, validate_candidate

class GeminiRunnerTests(unittest.TestCase):
    def test_timestamps(self):
        self.assertEqual(timestamp("24:40"), 1480)
        self.assertEqual(timestamp("1:02:03.5"), 3723.5)
        for bad in ("nan", "-1", "invalid", "1:2:3:4"):
            with self.assertRaises(ValueError if False else __import__("argparse").ArgumentTypeError):
                timestamp(bad)

    def test_windows(self):
        self.assertEqual(list(windows(1480, 1660, 70)),
                         [(1480, 1550), (1550, 1620), (1620, 1660)])

    def test_candidate(self):
        valid = dict(rallies=[], player_rallies=[], rotation_sets={},
                     participants=[], replay_windows=[], unresolved=[],
                     coverage={}, observations=[])
        self.assertEqual(validate_candidate(valid), valid)
        with self.assertRaises(ValueError):
            validate_candidate({})
        with self.assertRaises(ValueError):
            validate_candidate(dict(valid, rallies={}))

if __name__ == "__main__":
    unittest.main()
