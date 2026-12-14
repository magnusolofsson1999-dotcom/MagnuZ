import unittest
from copy import deepcopy
from datetime import datetime,timezone,timedelta
from release25 import validate,page
from league_registry import NAMES
NOW=datetime(2026,12,14,12,tzinfo=timezone.utc)
P={"home_win":.5,"draw":.25,"away_win":.25,"over_1_5":.8,"over_2_5":.6,"over_3_5":.3,"btts":.5}
def setup():
    m={"id":1,"home":"A","away":"B","kickoff_utc":(NOW+timedelta(days=2)).isoformat(),"probabilities":dict(P)}
    base={"created_utc":NOW.isoformat(),"valid_until":(NOW+timedelta(days=1)).isoformat(),"london_day":"2026-12-14"}
    current=dict(base,version="1.3",leagues=[{"slug":s,"status":"ok" if s=="pl" else "blocked","quality":{"status":"candidate"} if s=="pl" else None,"fixtures":[deepcopy(m)] if s=="pl" else []} for s in NAMES])
    details=dict(base,version="2.0",matches=[dict(deepcopy(m),slug="pl")])
    performance={"leagues":[{"league":n,"registered":int(s=="pl"),"pending":int(s=="pl"),"settled":0,"void":0} for s,n in NAMES.items()]}
    ledger={"entries":{"pl:2026:1":{"league":"pl","model":"1.3","status":"pending"}}}
    return current,details,performance,ledger
class ReleaseTests(unittest.TestCase):
    def test_valid(self):
        r=validate(*setup(),NOW);self.assertEqual(r["forecast_count"],1);self.assertEqual(r["registered"],1);self.assertIn("Driftstatus",page(r))
    def test_missing_detail(self):
        c,d,p,l=setup();d["matches"]=[]
        with self.assertRaises(ValueError):validate(c,d,p,l,NOW)
    def test_blocked_forecast(self):
        c,d,p,l=setup();c["leagues"][0]["status"]="blocked"
        with self.assertRaises(ValueError):validate(c,d,p,l,NOW)
    def test_stale(self):
        with self.assertRaises(ValueError):validate(*setup(),NOW+timedelta(hours=2))
    def test_report_disagreement(self):
        c,d,p,l=setup();p["leagues"][0]["registered"]=2
        with self.assertRaises(ValueError):validate(c,d,p,l,NOW)
    def test_probability_mismatch(self):
        c,d,p,l=setup();d["matches"][0]["probabilities"]["btts"]=.9
        with self.assertRaises(ValueError):validate(c,d,p,l,NOW)
if __name__=="__main__":unittest.main()
