import unittest
from copy import deepcopy
from state_guard import validate

P={"home_win":.5,"draw":.25,"away_win":.25,"over_1_5":.8,"over_2_5":.6,"over_3_5":.3,"btts":.5}
def fixture():
    e={"league":"pl","model":"1.3","forecast_utc":"2026-12-14T12:00:00+00:00","registered_utc":"2026-12-14T12:00:10+00:00","kickoff_utc":"2026-12-19T15:00:00+00:00","probabilities":dict(P),"status":"pending"}
    return {"prospective":{"entries":{"k":e}},"benchmark":{"entries":{}},"shadow":{"entries":{}}}
class GuardTests(unittest.TestCase):
    def test_unchanged(self):
        old=fixture();self.assertEqual(validate(old,deepcopy(old))["prospective"],1)
    def test_deleted(self):
        old=fixture();new=deepcopy(old);new["prospective"]["entries"].clear()
        with self.assertRaises(ValueError):validate(old,new)
    def test_changed_probability(self):
        old=fixture();new=deepcopy(old);new["prospective"]["entries"]["k"]["probabilities"]["btts"]=.9
        with self.assertRaises(ValueError):validate(old,new)
    def test_settlement(self):
        old=fixture();new=deepcopy(old);new["prospective"]["entries"]["k"].update(status="settled",score=[2,1],settled_utc="2026-12-19T18:00:00+00:00")
        self.assertEqual(validate(old,new)["prospective"],1)
    def test_early_settlement(self):
        old=fixture();new=deepcopy(old);new["prospective"]["entries"]["k"].update(status="settled",score=[2,1],settled_utc="2026-12-19T14:00:00+00:00")
        with self.assertRaises(ValueError):validate(old,new)
    def test_void_terminal(self):
        old=fixture();old["prospective"]["entries"]["k"]["status"]="void";new=deepcopy(old);new["prospective"]["entries"]["k"]["status"]="pending"
        with self.assertRaises(ValueError):validate(old,new)
    def test_orphan_benchmark(self):
        old=fixture();new=deepcopy(old);e=new["prospective"]["entries"]["k"];b={k:e[k] for k in ("league","model","forecast_utc","registered_utc","kickoff_utc")};b.update(probabilities=dict(P),model_probabilities=dict(P));new["benchmark"]["entries"]["orphan"]=b
        with self.assertRaises(ValueError):validate(old,new)
if __name__=="__main__":unittest.main()
