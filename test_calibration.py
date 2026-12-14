import unittest
from calibration import reliability,wilson,summarize
class CalibrationTests(unittest.TestCase):
    def test_empty(self):
        r=reliability([]);self.assertIsNone(r["ece"]);self.assertEqual(r["n"],0)
    def test_perfect(self):
        r=reliability([(0.0,0),(1.0,1)]);self.assertEqual(r["ece"],0);self.assertEqual(r["bins"][-1]["n"],1)
    def test_known_bias(self):
        r=reliability([(.75,1),(.75,0)]);self.assertAlmostEqual(r["ece"],.25);self.assertAlmostEqual(r["observed_minus_expected"],-.25)
    def test_boundaries(self):
        r=reliability([(.2,0),(.4,1),(.6,0),(.8,1),(1.,1)]);self.assertEqual([b["n"] for b in r["bins"]],[0,1,1,1,2])
    def test_interval(self):
        low,high=wilson(0,10);self.assertAlmostEqual(low,0);self.assertGreater(high,0);self.assertLess(high,1);self.assertIsNone(wilson(0,0))
    def test_invalid(self):
        for p in (float("nan"),1.1,-.1):
            with self.assertRaises(ValueError):reliability([(p,0)])
    def test_pending_excluded(self):
        self.assertTrue(all(l["settled"]==0 for l in summarize({"entries":{"a":{"league":"pl","model":"1.3","status":"pending"}}})))
if __name__=="__main__":unittest.main()
