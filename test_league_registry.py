"""Check that the additional leagues propagate through the entire research pipeline."""
import unittest
from datetime import datetime, timezone, timedelta
from league_registry import LEAGUES, NAMES
import current_research, prospective, benchmark, shadow, match_detail
from source_health import probe
from test_match_detail import setup

class LeagueExpansionTests(unittest.TestCase):
    def test_registry(self):
        self.assertEqual(len(NAMES),5)
        for slug,name,expected,teams in LEAGUES:
            self.assertEqual(expected,teams*(teams-1))
        self.assertEqual(current_research.LEAGUES,LEAGUES)
        for mod in (prospective,benchmark,shadow,match_detail):
            self.assertEqual(mod.NAMES,NAMES)
    def test_third_league_match_detail(self):
        report,snapshots=setup()
        report["leagues"][0]["slug"]="bl2"
        report["leagues"][0]["league"]=NAMES["bl2"]
        snapshots["bl2"]=snapshots.pop("pl")
        now=datetime.fromisoformat(report["created_utc"])
        d=match_detail.detail(report,snapshots,now)
        self.assertEqual(len(d["matches"]),1)
        self.assertEqual(d["matches"][0]["slug"],"bl2")
    def test_unavailable_league(self):
        def fail(url):raise OSError()
        self.assertEqual(probe(datetime(2026,12,14,tzinfo=timezone.utc).date(),fail,"ERE",306),{"status":"unavailable"})
    def test_empty_ledger_includes_new_leagues(self):
        r=prospective.summary({"entries":{}})
        self.assertEqual({x["league"] for x in r},set(NAMES.values()))
        self.assertTrue(all(x["registered"]==0 for x in r))
if __name__=="__main__":unittest.main()
