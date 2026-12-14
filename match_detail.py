"""Detailed, read-only match analysis derived from the validated current report."""
import argparse, json, math
from datetime import datetime, timezone, timedelta
from pathlib import Path
from current_research import UK, poisson
from prospective import check_probs
from mobile_home import decorate
from league_registry import NAMES

def utc(value):
    dt=datetime.fromisoformat(value)
    if dt.tzinfo is None:raise ValueError("Missing timezone")
    return dt.astimezone(timezone.utc)

def team_stats(rows,team,day,venue=None):
    results=[]
    for r in rows:
        if r["goals"] is None or r["day"]>=day:continue
        side="home" if r["home_id"]==team else "away" if r["away_id"]==team else None
        if not side or (venue and side!=venue):continue
        g=r["goals"]
        if len(g)!=2 or not all(type(v) is int and 0<=v<=30 for v in g):raise ValueError("Invalid goals")
        gf,ga=g if side=="home" else g[::-1]
        results.append((utc(r["kickoff_utc"]),gf,ga,r["away"] if side=="home" else r["home"],side))
    results.sort(reverse=True)
    n=len(results)
    w=sum(a>b for _,a,b,_,_ in results);d=sum(a==b for _,a,b,_,_ in results)
    gf=sum(a for _,a,_,_,_ in results);ga=sum(b for _,_,b,_,_ in results)
    return {"n":n,"wins":w,"draws":d,"losses":n-w-d,"goals_for":gf,"goals_against":ga,"gf_avg":gf/n if n else None,"ga_avg":ga/n if n else None,"clean_sheets":sum(b==0 for _,_,b,_,_ in results),"last_five":[{"kickoff_utc":t.isoformat(),"gf":a,"ga":b,"opponent":o,"venue":s,"result":"W" if a>b else "D" if a==b else "L"} for t,a,b,o,s in results[:5]]}

def detail(report,snapshots,now):
    made=utc(report["created_utc"]);expires=utc(report["valid_until"]);day=report["london_day"]
    if report["version"]!="1.3" or made>now or now>=expires or now-made>timedelta(hours=1) or day!=str(now.astimezone(UK).date()):raise ValueError("Stale or unexpected report")
    output=[]
    for l in report["leagues"]:
        slug=l["slug"]
        if slug not in NAMES or l["status"]!="ok" or l.get("quality",{}).get("status")!="candidate":continue
        snap=snapshots.get(slug)
        if not snap or utc(snap["retrieved_utc"])!=made or snap.get("source")!=l.get("source"):continue
        rows=snap["matches"];by_id={r["id"]:r for r in rows}
        if len(by_id)!=len(rows):raise ValueError("Duplicate fixture")
        for m in l["fixtures"]:
            r=by_id.get(m["id"]);p=m["probabilities"]
            if not r or r["goals"] is not None or any(r[k]!=m[k] for k in ("home","away","kickoff_utc")):raise ValueError("Fixture mismatch")
            if utc(r["kickoff_utc"])<=now:continue
            if not check_probs(p):raise ValueError("Invalid probabilities")
            lh=p["expected_home_goals"];la=p["expected_away_goals"]
            if not all(type(x) in (int,float) and math.isfinite(x) and .05<=x<=8 for x in (lh,la)):raise ValueError("Invalid goal means")
            h,a=r["home_id"],r["away_id"]
            home=team_stats(rows,h,day);away=team_stats(rows,a,day)
            hv=team_stats(rows,h,day,"home");av=team_stats(rows,a,day,"away")
            if hv["n"]!=p["home_samples"] or av["n"]!=p["away_samples"]:raise ValueError("Sample mismatch")
            grid=[{"home":i,"away":j,"p":x*y} for i,x in enumerate(poisson(lh)) for j,y in enumerate(poisson(la))]
            top=sorted(grid,key=lambda x:(-x["p"],x["home"],x["away"]))[:5]
            output.append({"league":l["league"],"slug":slug,"id":m["id"],"home":m["home"],"away":m["away"],"kickoff_utc":m["kickoff_utc"],"probabilities":p,"home_all":home,"away_all":away,"home_venue":hv,"away_venue":av,"score_distribution":top})
    return {"version":"2.0","created_utc":made.isoformat(),"valid_until":expires.isoformat(),"london_day":day,"attribution":report["attribution"],"license":report["license"],"matches":output}

def publish(site):
    site=Path(site);r=json.loads((site/"current-research.json").read_text())
    snaps={s:json.loads((site/f"openligadb-{s}.json").read_text()) for s in NAMES if (site/f"openligadb-{s}.json").is_file()}
    out=detail(r,snaps,datetime.now(timezone.utc))
    (site/"match-detail.json").write_text(json.dumps(out,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    page=Path(__file__).with_name("match-detail.html").read_text(encoding="utf-8")
    (site/"match-detail.html").write_text(decorate(page,"current-research.html"),encoding="utf-8")
    match=site/"current-research.html";s=match.read_text(encoding="utf-8")
    anchor="el('small',fmt.format(kickoff)+' (svensk tid)',a);"
    if anchor not in s:raise ValueError("Match view link anchor missing")
    insert="const link=el('a','Detaljerad matchanalys',el('p',null,a));link.href='match-detail.html?league='+encodeURIComponent(league.slug)+'&id='+encodeURIComponent(m.id);"
    match.write_text(s.replace(anchor,anchor+insert,1),encoding="utf-8")
    index=site/"index.html";s=index.read_text(encoding="utf-8")
    anchor='Free Edition · version 1.9'
    if anchor not in s:raise ValueError("Dashboard version anchor missing")
    s=s.replace(anchor,"Free Edition · version 2.1",1)
    anchor='<a href="current-research.html">Visa matchanalysen</a>'
    if anchor not in s:raise ValueError("Dashboard link anchor missing")
    index.write_text(s.replace(anchor,anchor+'<p><a href="match-detail.html">Detaljerad lagjämförelse</a></p>',1),encoding="utf-8")
    print(json.dumps({"match_detail":{"matches":len(out["matches"]),"leagues":sorted({m["league"] for m in out["matches"]})}},ensure_ascii=False))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",required=True);a=p.parse_args();publish(a.site)
