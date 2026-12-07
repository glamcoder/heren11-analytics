import unittest
import datetime as dt
from analyze import perspective, calculate, TEAM

class AnalyticsTests(unittest.TestCase):
    def game(self, scores):
        return dict(home=TEAM,away="Opponent",home_sets=sum(a>b for a,b in scores),away_sets=sum(a<b for a,b in scores),set_scores=scores,date="2026-12-04T19:15:00+01:00",url="match")
    def test_scoring(self):
        for scores, expected in [([(25,20)]*4,5), ([(25,20)]*3+[(20,25)],4), ([(25,20)]*2+[(20,25)]*2+[(15,10)],3)]:
            m=self.game(scores)
            self.assertEqual(perspective(m,TEAM)["points"],expected)
            self.assertEqual(perspective(m,"Opponent")["points"],5-expected)
            self.assertEqual(perspective(m,"Opponent")["scores"][0],[20,25])
    def test_cutoff_and_determinism(self):
        data={"standings":[{"team":TEAM},{"team":"Opponent"}],"results":[self.game([(25,20)]*4)]}
        self.assertEqual(calculate(data,dt.date(2026,12,4))["completed_matches"],0)
        self.assertEqual(calculate(data),calculate(data))
        self.assertEqual(calculate(data)["teams"][TEAM]["season"]["points"],5)
