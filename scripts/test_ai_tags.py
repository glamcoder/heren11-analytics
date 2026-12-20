import importlib.util
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "ai_tags", REPO / ".agents/skills/volleyball-match-analysis/scripts/ai_tags.py")
ai_tags = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ai_tags)


def ev(outcome, **kw):
    return dict({"outcome": outcome, "server": None, "reception": None}, **kw)


class FitTest(unittest.TestCase):
    """ai_tags.py validate: AI outcomes must fit the official score log."""

    rows = {"1:1": {"serving": "us", "winner": "us"}, "1:2": {"serving": "us", "winner": "them"},
            "1:3": {"serving": "them", "winner": "us"}, "1:4": {"serving": "unknown", "winner": "us"}}

    def problems(self, **rallies):
        return ai_tags.fit_problems({"rallies": rallies}, self.rows)

    def test_fitting_tags(self):
        self.assertEqual(self.problems(**{"1:1": ev("ace", server=7), "1:2": ev("serve_error", server=7),
                                          "1:3": ev("kill", reception={"player": 5, "grade": "positive"}),
                                          "1:4": ev("ace")}), [])

    def test_contradictions(self):
        out = self.problems(**{"1:1": ev("serve_error"), "1:2": ev("ace"), "1:3": ev("ace", server=7),
                               "9:9": ev("kill")})
        self.assertEqual(len(out), 5, out)
        self.assertTrue(any("9:9 is not in the published rally log" in p for p in out))
        self.assertTrue(any("server #7 given but the opponent served" in p for p in out))
        self.assertTrue(any("1:1: serve_error does not fit" in p for p in out))

    def test_reception_on_our_serve(self):
        self.assertEqual(len(self.problems(**{"1:1": ev("kill", reception={"player": 5, "grade": "positive"})})), 1)


if __name__ == "__main__":
    unittest.main()
