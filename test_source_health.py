import unittest,tempfile,json
from pathlib import Path
from datetime import date
from source_health import assess,probe,publish
TODAY=date(2026,12,14)
def row(i,d,finished):
    return {"matchID":i,"matchDateTimeUTC":d+"T13:00:00Z","matchIsFinished":finished,"matchResults":[{"resultTypeID":2,"pointsTeam1":2,"pointsTeam2":1}] if finished else []}
class TestSourceHealth(unittest.TestCase):
    def test_stale(self):
        r=assess([row(1,"2026-09-20",True),row(2,"2026-12-19",False)],TODAY)
        self.assertEqual(r["status"],"blocked");self.assertEqual(r["fixtures_next_7_days"],1)
    def test_premier_league_probe(self):
        calls=[]
        def getter(url):
            calls.append(url)
            return [row(1,"2026-12-13",True)]
        result=probe(TODAY,getter,"pl",380)
        self.assertEqual(calls,["https://api.openligadb.de/getmatchdata/pl/2026"])
        self.assertEqual(result["status"],"blocked")
        self.assertEqual(result["results"],1)
    def test_duplicates(self):
        with self.assertRaises(ValueError):assess([row(1,"2026-12-13",True)]*2,TODAY)
    def test_missing(self):
        r=assess([row(1,"2026-12-13",True),row(2,"2026-12-12",False)],TODAY)
        self.assertEqual(r["missing_past"],1)
    def test_failed_network(self):
        def fail(url):raise OSError()
        self.assertEqual(probe(TODAY,fail),{"status":"unavailable"})
    def test_future_result(self):
        with self.assertRaises(ValueError):assess([row(1,"2026-12-20",True)],TODAY)
    def test_report_and_escaping(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);site=p/"site";site.mkdir();(site/"index.html").write_text("<header></header>")
            report=p/"report.json";report.write_text(json.dumps({"status":"blocked","leagues":{"E0":{"latest":"2026-09-20","blocked":True,"reasons":["<script>"]}}}))
            publish(report,site,TODAY,lambda _: [row(1,"2026-09-20",True)])
            self.assertIn("&lt;script&gt;",(site/"data-health.html").read_text())
            self.assertIn("data-health.html",(site/"index.html").read_text())
if __name__=="__main__":unittest.main()
