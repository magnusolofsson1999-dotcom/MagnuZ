import unittest
from event_archive import counts

def data():
    return [{"matchId":1,"teamId":i%2+1,"id":i+1,"matchPeriod":"1H" if i<3 else "2H","eventName":a,"subEventName":b,"playerId":i+10} for i,(a,b) in enumerate([("Free Kick","Corner"),("Shot","Shot"),("Foul","Foul"),("Free Kick","Free kick shot"),("Free Kick","Penalty"),("Pass","Simple pass")])]
class EventArchiveTest(unittest.TestCase):
    def test_counts(self):
        r=counts(data(),1,6);self.assertEqual(r["metrics"]["corners"]["mean"],1);self.assertEqual(r["metrics"]["shots"]["mean"],3);self.assertEqual(r["metrics"]["fouls"]["mean"],1)
    def test_wrong_size(self):
        with self.assertRaises(ValueError):counts(data(),1,7)
    def test_duplicate(self):
        rows=data();rows[1]["id"]=rows[0]["id"]
        with self.assertRaises(ValueError):counts(rows,1,6)
    def test_missing_half(self):
        rows=data()
        for r in rows:r["matchPeriod"]="1H"
        with self.assertRaises(ValueError):counts(rows,1,6)
    def test_missing_team(self):
        rows=data()
        for r in rows:r["teamId"]=1
        with self.assertRaises(ValueError):counts(rows,1,6)
    def test_no_corners(self):
        rows=data();rows[0]["subEventName"]="Goal kick"
        with self.assertRaises(ValueError):counts(rows,1,6)
if __name__=="__main__":unittest.main()
