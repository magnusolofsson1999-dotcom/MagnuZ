import unittest
from copy import deepcopy
from datetime import datetime,timezone,timedelta
from benchmark import BASELINE,frequency,outcomes,register,summary
from prospective import KEYS
NOW=datetime(2026,12,14,12,tzinfo=timezone.utc)
P=dict(zip(KEYS,[.5,.25,.25,.8,.6,.3,.6]))
KICK=NOW+timedelta(days=2)
def fixture(now=NOW):
    rows=[{"id":i+10,"kickoff_utc":(now-timedelta(days=2)).isoformat(),"goals":[2,1]} for i in range(90)]
    row={"id":1,"kickoff_utc":KICK.isoformat(),"goals":None};rows.append(row)
    report={"version":"1.3","created_utc":now.isoformat(),"valid_until":(now+timedelta(days=1)).isoformat(),"leagues":[{"slug":"pl","season":2026,"status":"ok","quality":{"status":"candidate"},"fixtures":[{"id":1,"kickoff_utc":KICK.isoformat(),"probabilities":P.copy()}]}]}
    entry={"id":1,"league":"pl","season":2026,"status":"pending","model":"1.3","forecast_utc":now.isoformat(),"registered_utc":now.isoformat(),"kickoff_utc":KICK.isoformat(),"probabilities":P.copy()}
    return {"schema":1,"baseline":BASELINE,"entries":{}},{"entries":{"pl:2026:1":entry}},report,{"pl":{"retrieved_utc":now.isoformat(),"matches":rows}}
class BenchmarkTest(unittest.TestCase):
    def test_frequency_no_leakage(self):
        _,_,_,s=fixture();rows=s["pl"]["matches"];old=frequency(rows,NOW)
        rows.extend([{"kickoff_utc":NOW.isoformat(),"goals":[0,15]},{"kickoff_utc":KICK.isoformat(),"goals":[0,15]}])
        self.assertEqual(old,frequency(rows,NOW));self.assertEqual(old["n"],90)
        self.assertAlmostEqual(sum(old["probabilities"][k] for k in KEYS[:3]),1)
    def test_low_sample(self):
        self.assertIsNone(frequency([],NOW))
    def test_freeze(self):
        state,l,r,s=fixture();register(state,l,r,s,NOW);old=deepcopy(state)
        register(state,l,r,s,NOW);self.assertEqual(state,old);self.assertEqual(len(state["entries"]),1)
    def test_no_backfill(self):
        state,l,r,s=fixture();l["entries"]["pl:2026:1"]["forecast_utc"]=(NOW-timedelta(days=1)).isoformat()
        register(state,l,r,s,NOW);self.assertFalse(state["entries"]);self.assertEqual(summary(state,l)[0]["without_baseline"],1)
    def test_no_postkickoff(self):
        state,l,r,s=fixture();later=KICK+timedelta(minutes=1)
        r["created_utc"]=later.isoformat();r["valid_until"]=(later+timedelta(days=1)).isoformat();s["pl"]["retrieved_utc"]=later.isoformat()
        l["entries"]["pl:2026:1"]["forecast_utc"]=later.isoformat();l["entries"]["pl:2026:1"]["registered_utc"]=later.isoformat()
        register(state,l,r,s,later);self.assertFalse(state["entries"])
    def test_paired_metrics(self):
        state,l,r,s=fixture();register(state,l,r,s,NOW);e=l["entries"]["pl:2026:1"];e["status"]="settled";e["score"]=[2,1]
        a=summary(state,l)[0];self.assertEqual(a["settled"],1);self.assertAlmostEqual(a["metrics"][0]["model_brier"],.375);self.assertEqual(a["metrics"][0]["model_accuracy"],1)
    def test_empty(self):
        state,l,_,_=fixture();self.assertIsNone(summary(state,l)[0]["metrics"][0]["model_brier"])
    def test_frozen_mismatch(self):
        state,l,r,s=fixture();register(state,l,r,s,NOW);l["entries"]["pl:2026:1"]["probabilities"]["btts"]=.9
        with self.assertRaises(ValueError):summary(state,l)
if __name__=="__main__":unittest.main()
