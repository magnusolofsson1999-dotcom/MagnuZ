"""Experimental current-season score model. No bookmaker odds or wagers."""
import argparse, html, json, math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from source_health import fetch, assess, UK

from league_registry import LEAGUES
ATTR = "Data: OpenLigaDB (ODbL 1.0), https://www.openligadb.de/en/license"
LICENSE = "https://opendatacommons.org/licenses/odbl/1-0/"

def normalize(raw, today, expected, teams):
    quality = assess(raw, today, expected)
    if quality["status"] != "candidate":
        raise ValueError("Source quality gate failed")
    names, pairs, records = {}, set(), []
    for m in raw:
        pair = []
        for field in ("team1", "team2"):
            t = m[field]; i = t["teamId"]; name = t["teamName"]
            if type(i) is not int or i <= 0 or not isinstance(name, str) or not name.strip() or len(name)>120:
                raise ValueError("Invalid team")
            if i in names and names[i] != name: raise ValueError("Inconsistent team name")
            names[i] = name; pair.append(i)
        if pair[0] == pair[1] or tuple(pair) in pairs: raise ValueError("Duplicate or self fixture")
        pairs.add(tuple(pair))
        dt = datetime.fromisoformat(m["matchDateTimeUTC"].replace("Z","+00:00")).astimezone(timezone.utc)
        goals = None
        if m["matchIsFinished"]:
            score = next(s for s in m["matchResults"] if s["resultTypeID"] == 2)
            goals = [score["pointsTeam1"], score["pointsTeam2"]]
        records.append({"id":m["matchID"],"kickoff_utc":dt.isoformat(),"day":str(dt.astimezone(UK).date()),"home_id":pair[0],"away_id":pair[1],"home":names[pair[0]],"away":names[pair[1]],"goals":goals})
    if len(names)!=teams or len(pairs)!=teams*(teams-1):
        raise ValueError("Incomplete league fixture matrix")
    return records, quality

def poisson(lam):
    p=[math.exp(-lam)]
    for k in range(1,25): p.append(p[-1]*lam/k)
    total=sum(p)
    return [v/total for v in p]

def probability(rows, fixture, cutoff):
    """Use only matches on strictly earlier London dates, no future information."""
    hist=[r for r in rows if r["goals"] is not None and r["day"]<cutoff]
    if len(hist)<80: return None
    h=[r["goals"] for r in hist if r["home_id"]==fixture["home_id"]]
    a=[r["goals"] for r in hist if r["away_id"]==fixture["away_id"]]
    if min(len(h),len(a))<5:return None
    avg=[sum(r["goals"][j] for r in hist)/len(hist) for j in (0,1)]
    if min(avg)<=0:return None
    shrink=lambda rows,j:(sum(g[j] for g in rows)+5*avg[j])/(len(rows)+5)
    lh=max(.05,min(8,shrink(h,0)*shrink(a,0)/avg[0]))
    la=max(.05,min(8,shrink(a,1)*shrink(h,1)/avg[1]))
    p=[0.0]*7
    for i,x in enumerate(poisson(lh)):
        for j,y in enumerate(poisson(la)):
            q=x*y
            p[0 if i>j else 1 if i==j else 2]+=q
            for k,threshold in enumerate((1,2,3),3):
                if i+j>threshold:p[k]+=q
            if i and j:p[6]+=q
    if not all(math.isfinite(x) and 0<=x<=1.00000001 for x in p):raise ValueError("Invalid probabilities")
    p=[min(1,max(0,x)) for x in p]
    return {"home_win":p[0],"draw":p[1],"away_win":p[2],"over_1_5":p[3],"over_2_5":p[4],"over_3_5":p[5],"btts":p[6],"expected_home_goals":lh,"expected_away_goals":la,"training_matches":len(hist),"home_samples":len(h),"away_samples":len(a)}

def league_data(slug,name,expected,teams,now,getter=fetch):
    today=now.astimezone(UK).date()
    season=today.year if today.month>=7 else today.year-1
    url=f"https://api.openligadb.de/getmatchdata/{slug}/{season}"
    data={"league":name,"slug":slug,"source":url,"season":season,"status":"blocked","fixtures":[]}
    try:
        raw=getter(url)
        data["quality"]=assess(raw,today,expected)
        if data["quality"]["status"]!="candidate":
            data["reason"]="Källdatan uppfyller inte kraven på aktualitet, resultat och komplett säsong"
            return data,[]
        rows,quality=normalize(raw,today,expected,teams)
        data["quality"]=quality
        for r in sorted(rows,key=lambda x:x["kickoff_utc"]):
            d=datetime.fromisoformat(r["day"]).date()
            if r["goals"] is not None or not today<d<=today+timedelta(days=7):continue
            if datetime.fromisoformat(r["kickoff_utc"])<=now:continue
            probs=probability(rows,r,str(today))
            if probs:data["fixtures"].append({k:r[k] for k in ("id","home","away","kickoff_utc")}|{"probabilities":probs})
        data["status"]="ok" if data["fixtures"] else "no_eligible_fixtures"
        return data, rows
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,OSError) as exc:
        data["fixtures"]=[]
        data["reason"]="Hämtning misslyckades" if isinstance(exc,OSError) else "Matchidentitet, schema eller data underkänd"
        return data, []

def dump(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False),encoding="utf-8")

def publish(site,now=None,getter=fetch):
    now=now or datetime.now(timezone.utc)
    site=Path(site); leagues=[]
    for args in LEAGUES:
        result,rows=league_data(*args,now,getter)
        if rows:
            filename="openligadb-"+result["slug"]+".json"
            dump(site/filename,{"attribution":ATTR,"license":LICENSE,"source":result["source"],"retrieved_utc":now.isoformat(),"transformation":"Selected match ID, team ID/name, kickoff UTC, London date and full-time goals; no other source fields.","matches":rows})
            result["data_file"]=filename
        leagues.append(result)
    report={"version":"1.3","created_utc":now.isoformat(),"valid_until":(now+timedelta(hours=24)).isoformat(),"london_day":str(now.astimezone(UK).date()),"model":"Experimental current-season Poisson, 5 prior matches per venue, no calibration","attribution":ATTR,"license":LICENSE,"leagues":leagues}
    dump(site/"current-research.json",report)
    template=Path(__file__).with_name("current-research.html").read_text(encoding="utf-8")
    (site/"current-research.html").write_text(template,encoding="utf-8")
    index=site/"index.html"; body=index.read_text(encoding="utf-8")
    link='<p style="margin:12px 0"><a href="current-research.html">Aktuella matchprognoser – experimentell modell</a></p>'
    if "</header>" not in body:raise ValueError("Missing header")
    if link not in body:index.write_text(body.replace("</header>","</header>"+link,1),encoding="utf-8")
    print(json.dumps({"current_research":[{"league":l["league"],"status":l["status"],"forecasts":len(l["fixtures"]),"quality":l.get("quality")} for l in leagues]},ensure_ascii=False))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",required=True);a=p.parse_args();publish(a.site)
