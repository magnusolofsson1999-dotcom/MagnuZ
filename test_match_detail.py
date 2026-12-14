import unittest
from datetime import datetime,timezone,timedelta
from copy import deepcopy
from match_detail import team_stats,detail
from current_research import probability
NOW=datetime(2026,12,14,12,tzinfo=timezone.utc)
def row(i,day,h,a,g):
    return {"id":i,"day":day,"kickoff_utc":day+"T13:00:00+00:00","home_id":h,"away_id":a,"home":str(h),"away":str(a),"goals":g}
def setup():
    rows=[row(i,"2026-12-01",1 if i%2 else 3,2 if i%2 else 4,[2,1]) for i in range(90)]
    m=row(100,"2026-12-19",1,2,None);rows.append(m)
    p=probability(rows,m,"2026-12-14")
    fixture={k:m[k] for k in ("id","home","away","kickoff_utc")}|{"probabilities":p}
    report={"version":"1.3","created_utc":NOW.isoformat(),"valid_until":(NOW+timedelta(days=1)).isoformat(),"london_day":"2026-12-14","attribution":"source","license":"license","leagues":[{"slug":"pl","league":"PL","source":"source","status":"ok","quality":{"status":"candidate"},"fixtures":[fixture]}]}
    return report,{"pl":{"retrieved_utc":NOW.isoformat(),"source":"source","matches":rows}}
class MatchDetailTest(unittest.TestCase):
    def test_stats_venue(self):
        r=[row(1,"2026-12-10",1,2,[2,1]),row(2,"2026-12-11",2,1,[3,1]),row(3,"2026-12-14",1,2,[99,0])]
        h=team_stats(r,1,"2026-12-14");self.assertEqual((h["n"],h["wins"],h["losses"],h["goals_for"],h["goals_against"]),(2,1,1,3,4))
        self.assertEqual(team_stats(r,1,"2026-12-14","home")["n"],1)
    def test_detail(self):
        r,s=setup();d=detail(r,s,NOW);m=d["matches"][0];self.assertEqual(m["home_venue"]["n"],45);self.assertEqual(len(m["score_distribution"]),5);self.assertLess(sum(x["p"] for x in m["score_distribution"]),1)
    def test_stale(self):
        r,s=setup()
        with self.assertRaises(ValueError):detail(r,s,NOW+timedelta(hours=2))
    def test_snapshot_mismatch(self):
        r,s=setup();s["pl"]["retrieved_utc"]=(NOW-timedelta(days=1)).isoformat();self.assertEqual(detail(r,s,NOW)["matches"],[])
    def test_bad_sample(self):
        r,s=setup();r["leagues"][0]["fixtures"][0]["probabilities"]["home_samples"]=0
        with self.assertRaises(ValueError):detail(r,s,NOW)
    def test_blocked(self):
        r,s=setup();r["leagues"][0]["status"]="blocked";self.assertEqual(detail(r,s,NOW)["matches"],[])
if __name__=="__main__":unittest.main()
