import unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from research_lab import replay,metrics,uncertainty,paired
from prospective import KEYS
P=dict(zip(KEYS,[.5,.25,.25,.8,.6,.3,.5]))
Q=dict(zip(KEYS,[.4,.3,.3,.7,.5,.2,.4]))
Y=(1,0,0,1,1,0,1)
NOW=datetime(2026,12,14,12,tzinfo=timezone.utc)
def row(i,day,goals):
    return {"id":i,"day":day,"kickoff_utc":day+"T13:00:00+00:00","home_id":1,"away_id":2,"goals":goals}
class LabTests(unittest.TestCase):
    def test_no_data(self):
        self.assertEqual(replay([],NOW)["evaluated"],0)
        self.assertIsNone(metrics([])[0]["model_brier"])
    def test_replay_cutoff(self):
        rows=[row(1,"2026-12-10",[2,1]),row(2,"2026-12-14",[3,2])]
        with patch("research_lab.probability",return_value=P) as model,patch("research_lab.frequency",return_value={"probabilities":Q}) as base:
            r=replay(rows,NOW);self.assertEqual(r["evaluated"],1);self.assertEqual(model.call_args.args[2],"2026-12-09")
            self.assertEqual(base.call_args.args[1].date().isoformat(),"2026-12-09")
    def test_duplicate(self):
        r=row(1,"2026-12-10",[1,0])
        with self.assertRaises(ValueError):replay([r,r],NOW)
    def test_missing_history(self):
        r=replay([row(1,"2026-12-10",[1,0])],NOW);self.assertEqual(r["excluded"],1)
    def test_metrics(self):
        r=metrics([("2026-12-10",P,Q,Y)])[0];self.assertAlmostEqual(r["model_brier"],.375);self.assertGreater(r["baseline_brier"],r["model_brier"])
    def test_minimum_uncertainty(self):
        r=uncertainty([("2026-12-10",P,Q,Y)]*100);self.assertIsNone(r["brier_ci"])
    def test_bootstrap(self):
        pairs=[((NOW+timedelta(days=i*7)).date().isoformat(),P,Q,Y) for i in range(20) for j in range(5)]
        r=uncertainty(pairs);self.assertEqual(r["status"],"descriptive");self.assertLess(r["brier_ci"][1],0);self.assertEqual(r,uncertainty(pairs))
    def test_orphan_pair(self):
        with self.assertRaises(ValueError):paired({"entries":{}},{"entries":{"k":{"league":"pl"}}},"pl")
if __name__=="__main__":unittest.main()
