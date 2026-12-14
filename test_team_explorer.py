import unittest
from team_explorer import aggregate,match_index,names
def data():
    matches=match_index([{"wyId":1,"teamsData":{"10":{"teamId":10,"side":"home"},"20":{"teamId":20,"side":"away"}}}],1)
    events=[]
    for i,(tid,period,event,sub,pid) in enumerate([(10,"1H","Free Kick","Corner",100),(20,"1H","Shot","Shot",200),(10,"2H","Pass","Simple pass",100),(20,"2H","Foul","Foul",200),(10,"2H","Free Kick","Penalty",0)]):
        events.append({"matchId":1,"teamId":tid,"id":i+1,"matchPeriod":period,"eventName":event,"subEventName":sub,"playerId":pid})
    return matches,events
class ExplorerTests(unittest.TestCase):
    def test_venue_and_totals(self):
        m,e=data();r=aggregate(e,m,5,{10:"A",20:"B"},{100:"X",200:"Y"})
        self.assertEqual(r["teams"][0]["stats"]["home"],[1,1,1,0,1])
        self.assertEqual(r["teams"][0]["stats"]["away"],[0,0,0,0,0])
        self.assertEqual(r["players"][0]["stats"]["all"],[1,1,0,0,1])
        self.assertEqual(len(r["players"]),2)
    def test_unknown_team(self):
        m,e=data();e[0]["teamId"]=999
        with self.assertRaises(ValueError):aggregate(e,m,5,{}, {})
    def test_duplicate_event(self):
        m,e=data();e[0]["id"]=e[1]["id"]
        with self.assertRaises(ValueError):aggregate(e,m,5,{}, {})
    def test_missing_half(self):
        m,e=data();e[1]["matchPeriod"]="2H"
        with self.assertRaises(ValueError):aggregate(e,m,5,{}, {})
    def test_metadata(self):
        self.assertEqual(names([{"wyId":1,"shortName":"X"}],"shortName"),{1:"X"})
        with self.assertRaises(ValueError):names([{"wyId":1,"shortName":"X"},{"wyId":1,"shortName":"Y"}],"shortName")
    def test_missing_matches(self):
        with self.assertRaises(ValueError):match_index([],1)
if __name__=="__main__":unittest.main()
