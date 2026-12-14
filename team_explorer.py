"""Historical team and player event explorer, Wyscout 2017/18. No current-player predictions."""
import argparse, hashlib, io, json, urllib.request, zipfile
from collections import Counter, defaultdict
from pathlib import Path
from event_archive import download, SPECS, ATTR, DOI, LICENSE

EVENT_HASH="877e015b716ffdeea18f04418e3f24fed307ed03c37ff305cabe1f47c4822a45"
MATCH_URL="https://ndownloader.figshare.com/files/14464622"
TEAM_URL="https://ndownloader.figshare.com/files/15073697"
PLAYER_URL="https://ndownloader.figshare.com/files/15073721"
FIELDS=("corners","shots","fouls","passes")
VENUES=("all","home","away")

def fetch_small(url):
    req=urllib.request.Request(url,headers={"User-Agent":"FootballAI-Free/1.8 historical research"})
    with urllib.request.urlopen(req,timeout=45) as r:raw=r.read(25_000_001)
    if len(raw)>25_000_000:raise ValueError("Metadata too large")
    return raw

def member(z,filename,max_size):
    found=[f for f in z.infolist() if f.filename.rsplit("/",1)[-1]==filename]
    if len(found)!=1 or found[0].file_size>max_size:raise ValueError("Invalid archive member "+filename)
    with z.open(found[0]) as f:return json.load(f)

def names(rows,field):
    result={}
    for r in rows:
        i=r["wyId"];name=r[field]
        if type(i) is not int or i<=0 or i in result or not isinstance(name,str) or not name.strip():raise ValueError("Invalid name metadata")
        result[i]=name
    return result

def match_index(matches,n):
    if not isinstance(matches,list) or len(matches)!=n:raise ValueError("Invalid match count")
    result={}
    for m in matches:
        i=m["wyId"];sides={}
        for k,t in m["teamsData"].items():
            tid=int(k)
            if t["teamId"]!=tid or t["side"] not in ("home","away") or t["side"] in sides:raise ValueError("Invalid team side")
            sides[t["side"]]=tid
        if type(i) is not int or i in result or set(sides)!={"home","away"} or sides["home"]==sides["away"]:raise ValueError("Invalid match")
        result[i]={v:k for k,v in sides.items()}
    return result

def event_field(e):
    event=e["eventName"];sub=e["subEventName"]
    if event=="Free Kick" and sub=="Corner":return "corners"
    if event=="Shot" or (event=="Free Kick" and sub in ("Free kick shot","Penalty")):return "shots"
    if event=="Foul":return "fouls"
    if event=="Pass":return "passes"
    return None

def aggregate(events,matches,n_events,team_names,player_names):
    if not isinstance(events,list) or len(events)!=n_events:raise ValueError("Unexpected event count")
    team_counts=defaultdict(Counter);player_counts=defaultdict(Counter)
    player_games=defaultdict(set);team_games=defaultdict(set);coverage=defaultdict(set);seen=set()
    for mid,teams in matches.items():
        for tid,side in teams.items():
            for venue in ("all",side):team_games[(tid,venue)].add(mid)
    for e in events:
        mid=e["matchId"];tid=e["teamId"];eid=e["id"];period=e["matchPeriod"]
        if type(eid) is not int or eid in seen or mid not in matches or tid not in matches[mid] or period not in ("1H","2H"):raise ValueError("Invalid event or match identity")
        seen.add(eid);coverage[(mid,tid)].add(period)
        side=matches[mid][tid];f=event_field(e);pid=e.get("playerId")
        for venue in ("all",side):
            if f:team_counts[(tid,venue)][f]+=1
            if type(pid) is int and pid>0:
                pkey=(pid,tid,venue);player_games[pkey].add(mid)
                if f:player_counts[pkey][f]+=1
    if any(coverage[(mid,tid)]!={"1H","2H"} for mid,teams in matches.items() for tid in teams):raise ValueError("Missing team/half coverage")
    def stat(c,n):return [n]+[c[f] for f in FIELDS]
    teams=[]
    for tid in sorted({k[0] for k in team_games}):
        teams.append({"id":tid,"name":team_names.get(tid,"Lag-ID "+str(tid)),"stats":{v:stat(team_counts[(tid,v)],len(team_games[(tid,v)])) for v in VENUES}})
    players=[]
    for pid,tid in sorted({k[:2] for k in player_games}):
        players.append({"id":pid,"team_id":tid,"name":player_names.get(pid,"Spelar-ID "+str(pid)),"team":team_names.get(tid,"Lag-ID "+str(tid)),"stats":{v:stat(player_counts[(pid,tid,v)],len(player_games[(pid,tid,v)])) for v in VENUES}})
    return {"teams":teams,"players":players,"matches":len(matches),"events":len(events)}

def build():
    raw=download()
    if hashlib.sha256(raw).hexdigest()!=EVENT_HASH:raise ValueError("Event archive hash changed")
    mraw=fetch_small(MATCH_URL);traw=fetch_small(TEAM_URL);praw=fetch_small(PLAYER_URL)
    tn=names(json.loads(traw),"name");pn=names(json.loads(praw),"shortName")
    result={"schema":1,"season":"2017/18","source":DOI,"license":LICENSE,"attribution":ATTR,"event_sha256":EVENT_HASH,"metadata_sha256":{"matches":hashlib.sha256(mraw).hexdigest(),"teams":hashlib.sha256(traw).hexdigest(),"players":hashlib.sha256(praw).hexdigest()},"columns":["matches","corners","shots","fouls","passes"],"leagues":[]}
    with zipfile.ZipFile(io.BytesIO(raw)) as ez,zipfile.ZipFile(io.BytesIO(mraw)) as mz:
        for country,(league,n,ne) in SPECS.items():
            mi=match_index(member(mz,"matches_"+country+".json",25_000_000),n)
            events=member(ez,"events_"+country+".json",350_000_000)
            result["leagues"].append({"league":league,**aggregate(events,mi,ne,tn,pn)})
            del events
    return result

def publish(site,state,refresh=False):
    site=Path(site);state=Path(state);report=None
    if state.exists():
        report=json.loads(state.read_text(encoding="utf-8"))
        if report.get("schema")!=1 or report.get("event_sha256")!=EVENT_HASH or len(report.get("leagues",[]))!=5:raise ValueError("Invalid explorer state")
    elif refresh:
        try:report=build()
        except (OSError,ValueError,TypeError,KeyError,AttributeError,RuntimeError,zipfile.BadZipFile) as e:
            print("Explorer source unavailable:",type(e).__name__,str(e)[:160])
        if report is not None:
            state.parent.mkdir(parents=True,exist_ok=True)
            tmp=state.with_suffix(".tmp");tmp.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(",",":")),encoding="utf-8");tmp.replace(state)
    if report:
        (site/"team-explorer.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(",",":")),encoding="utf-8")
    (site/"team-explorer.html").write_text(Path(__file__).with_name("team-explorer.html").read_text(encoding="utf-8"),encoding="utf-8")
    index=site/"index.html";body=index.read_text(encoding="utf-8");link='<p style="margin:12px 0"><a href="team-explorer.html">Sök historisk lag- och spelarstatistik</a></p>'
    if "</header>" not in body:raise ValueError("Missing header")
    if link not in body:index.write_text(body.replace("</header>","</header>"+link,1),encoding="utf-8")
    print(json.dumps({"team_explorer":{"status":"ok" if report else "unavailable","matches":sum(l["matches"] for l in report["leagues"]) if report else 0,"leagues":[{"league":l["league"],"teams":len(l["teams"]),"player_team_records":len(l["players"])} for l in report["leagues"]] if report else []}},ensure_ascii=False))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",required=True);p.add_argument("--state",required=True);p.add_argument("--refresh",action="store_true");a=p.parse_args();publish(a.site,a.state,a.refresh)
