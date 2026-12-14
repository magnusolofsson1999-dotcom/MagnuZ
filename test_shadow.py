import unittest
from datetime import datetime,timezone,timedelta
from copy import deepcopy
from shadow import CANDIDATE,register,summarize,gate
from benchmark import BASELINE
from prospective import MODEL,KEYS
NOW=datetime(2026,12,14,12,tzinfo=timezone.utc)
P=dict(zip(KEYS,[.5,.25,.25,.8,.6,.3,.6]))
Q=dict(zip(KEYS,[.4,.3,.3,.7,.5,.2,.5]))
def fixture():
    e={"league":"pl","model":MODEL,"forecast_utc":NOW.isoformat(),"registered_utc":NOW.isoformat(),"kickoff_utc":(NOW+timedelta(days=2)).isoformat(),"status":"pending","probabilities":dict(P)}
    b={"league":"pl","model":MODEL,"baseline":BASELINE,"forecast_utc":e["forecast_utc"],"registered_utc":e["registered_utc"],"kickoff_utc":e["kickoff_utc"],"probabilities":dict(Q),"model_probabilities":dict(P)}
    return {"schema":1,"candidate":CANDIDATE,"entries":{}},{"entries":{"k":b}},{"entries":{"k":e}}
class ShadowTest(unittest.TestCase):
    def test_blend(self):
        s,b,l=fixture();register(s,b,l,NOW);self.assertAlmostEqual(s["entries"]["k"]["shadow"]["home_win"],.475)
    def test_no_backfill(self):
        s,b,l=fixture();register(s,b,l,NOW+timedelta(hours=1));self.assertFalse(s["entries"])
    def test_freeze(self):
        s,b,l=fixture();register(s,b,l,NOW);old=deepcopy(s);register(s,b,l,NOW);self.assertEqual(s,old)
    def test_late(self):
        s,b,l=fixture();register(s,b,l,NOW+timedelta(days=2));self.assertFalse(s["entries"])
    def test_settle(self):
        s,b,l=fixture();register(s,b,l,NOW);l["entries"]["k"].update(status="settled",score=[2,1]);r=summarize(s,l)[0];self.assertEqual(r["settled"],1);self.assertEqual(r["gate"]["status"],"collecting")
    def test_empty(self):
        self.assertEqual(gate([])["status"],"collecting")
    def test_immutable(self):
        s,b,l=fixture();register(s,b,l,NOW);l["entries"]["k"]["probabilities"]["home_win"]=.1
        with self.assertRaises(ValueError):summarize(s,l)
    def test_gate_thresholds(self):
        s,b,l=fixture();register(s,b,l,NOW);e=l["entries"]["k"];shadow=s["entries"]["k"];y=(1,0,0,1,1,0,1)
        self.assertEqual(gate([(e,shadow,y)]*100)["status"],"collecting")
        pairs=[(dict(e,kickoff_utc=(NOW+timedelta(days=i*7)).isoformat()),shadow,y) for i in range(20) for j in range(5)]
        self.assertEqual(gate(pairs)["status"],"retain_production")
if __name__=="__main__":unittest.main()
