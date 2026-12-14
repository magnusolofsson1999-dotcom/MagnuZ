import unittest
from datetime import datetime,timezone
from current_research import poisson, probability, normalize, league_data
NOW=datetime(2026,12,14,12,tzinfo=timezone.utc)
def rows():
    return [{"day":"2026-12-01","goals":[2,1],"home_id":i%3+1,"away_id":(i+1)%3+1} for i in range(90)]
class CurrentResearchTests(unittest.TestCase):
    def test_poisson(self):
        for x in (.05,1,8):self.assertAlmostEqual(sum(poisson(x)),1)
    def test_probabilities(self):
        p=probability(rows(),{"home_id":1,"away_id":2},"2026-12-14")
        self.assertAlmostEqual(p["home_win"]+p["draw"]+p["away_win"],1)
        self.assertGreaterEqual(p["over_1_5"],p["over_2_5"]);self.assertGreaterEqual(p["over_2_5"],p["over_3_5"])
    def test_future_and_same_day_excluded(self):
        r=rows();f={"home_id":1,"away_id":2}
        p=probability(r,f,"2026-12-14")
        r.extend([{"day":"2026-12-14","goals":[20,0],"home_id":1,"away_id":2},{"day":"2026-12-15","goals":[20,0],"home_id":1,"away_id":2}])
        self.assertEqual(p,probability(r,f,"2026-12-14"))
    def test_missing_history(self):
        self.assertIsNone(probability(rows()[:10],{"home_id":1,"away_id":2},"2026-12-14"))
        self.assertIsNone(probability(rows(),{"home_id":99,"away_id":2},"2026-12-14"))
    def test_network_failure(self):
        def fail(url):raise OSError()
        result,r=league_data("pl","PL",380,20,NOW,fail)
        self.assertEqual(result["status"],"blocked");self.assertFalse(r);self.assertFalse(result["fixtures"])
    def test_incomplete_source(self):
        with self.assertRaises(ValueError):normalize([],NOW.date(),380,20)
if __name__=="__main__":unittest.main()
