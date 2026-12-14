import unittest
from datetime import datetime,timezone,timedelta
from copy import deepcopy
from prospective import update,summary,check_probs
BASE=datetime(2026,12,14,12,tzinfo=timezone.utc)
KICK=BASE+timedelta(days=2)
P={"home_win":.5,"draw":.25,"away_win":.25,"over_1_5":.8,"over_2_5":.6,"over_3_5":.3,"btts":.6}
def setup(now=BASE,goals=None,kick=KICK):
    row={"id":1,"home_id":1,"away_id":2,"home":"A","away":"B","kickoff_utc":kick.isoformat(),"goals":goals}
    return {"version":"1.3","created_utc":now.isoformat(),"valid_until":(now+timedelta(days=1)).isoformat(),"leagues":[{"slug":"pl","season":2026,"status":"ok","quality":{"status":"candidate"},"fixtures":[{"id":1,"kickoff_utc":kick.isoformat(),"probabilities":dict(P)}]}]},{"pl":{"retrieved_utc":now.isoformat(),"matches":[row]}}
class ProspectiveTest(unittest.TestCase):
    def test_freeze(self):
        r,s=setup();l=update({"entries":{}},r,s,BASE);old=deepcopy(l)
        r["leagues"][0]["fixtures"][0]["probabilities"]["btts"]=.9
        self.assertEqual(update(l,r,s,BASE),old)
    def test_settle(self):
        r,s=setup();l=update({"entries":{}},r,s,BASE)
        now=KICK+timedelta(days=1);r,s=setup(now,[2,1]);update(l,r,s,now)
        a=summary(l)[0];self.assertEqual(a["settled"],1);self.assertEqual(a["metrics"][0]["accuracy"],1);self.assertEqual(a["metrics"][2]["accuracy"],1)
    def test_no_late_registration(self):
        r,s=setup(KICK+timedelta(minutes=1));self.assertFalse(update({"entries":{}},r,s,KICK+timedelta(minutes=1))["entries"])
    def test_changed_fixture_void(self):
        r,s=setup();l=update({"entries":{}},r,s,BASE)
        r,s=setup(BASE+timedelta(hours=1),kick=KICK+timedelta(days=1));update(l,r,s,BASE+timedelta(hours=1));self.assertEqual(summary(l)[0]["void"],1)
    def test_empty_metrics(self):
        self.assertIsNone(summary({"entries":{}})[0]["metrics"][0]["accuracy"])
    def test_invalid_probs(self):
        self.assertFalse(check_probs(dict(P,home_win=2)));self.assertFalse(check_probs(dict(P,over_3_5=.9)))
    def test_stale(self):
        r,s=setup()
        with self.assertRaises(ValueError):update({"entries":{}},r,s,BASE+timedelta(hours=2))
    def test_no_snapshot(self):
        r,s=setup();self.assertFalse(update({"entries":{}},r,{},BASE)["entries"])
if __name__=="__main__":unittest.main()
