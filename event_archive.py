"""Historical event counts from the public 2017/18 Wyscout dataset (CC BY 4.0)."""
import argparse, hashlib, html, io, json, statistics, urllib.request, zipfile
from pathlib import Path
from collections import defaultdict, Counter

URL="https://ndownloader.figshare.com/files/14464685"
DOI="https://doi.org/10.6084/m9.figshare.c.4415000.v5"
LICENSE="https://creativecommons.org/licenses/by/4.0/"
ATTR="Pappalardo, Luca; Massucco, Emanuele (2019): Soccer match event dataset. Wyscout event data."
SPECS={"England":("Premier League",380,643150),"Germany":("Bundesliga",306,519407),"Spain":("La Liga",380,628659),"Italy":("Serie A",380,647372),"France":("Ligue 1",380,632807)}
FIELDS=("corners","shots","fouls")

def counts(events,expected_matches,expected_events):
    if not isinstance(events,list) or len(events)!=expected_events:raise ValueError("Unexpected event count")
    matches=defaultdict(Counter);teams=defaultdict(set);periods=defaultdict(set);ids=set();players=set()
    for e in events:
        mid=e["matchId"];tid=e["teamId"];eid=e["id"];period=e["matchPeriod"]
        if any(type(x) is not int or x<=0 for x in (mid,tid,eid)) or eid in ids:raise ValueError("Invalid or duplicate event")
        ids.add(eid);teams[mid].add(tid);periods[mid].add(period)
        if period not in ("1H","2H"):raise ValueError("Unexpected period")
        m=matches[mid];event=e["eventName"];sub=e["subEventName"]
        if event=="Free Kick" and sub=="Corner":m["corners"]+=1
        if event=="Shot" or (event=="Free Kick" and sub in ("Free kick shot","Penalty")):m["shots"]+=1
        if event=="Foul":m["fouls"]+=1
        pid=e.get("playerId")
        if type(pid) is int and pid>0:players.add(pid)
    if len(matches)!=expected_matches or any(len(teams[k])!=2 or periods[k]!={"1H","2H"} for k in matches):raise ValueError("Incomplete match coverage")
    result={"matches":len(matches),"events":len(events),"distinct_player_ids":len(players),"metrics":{}}
    for field in FIELDS:
        vals=[m[field] for m in matches.values()]
        if not any(vals):raise ValueError("No matching events for "+field)
        threshold={"corners":9,"shots":24,"fouls":24}[field]
        result["metrics"][field]={"mean":statistics.mean(vals),"median":statistics.median(vals),"min":min(vals),"max":max(vals),"threshold":threshold+0.5,"above_count":sum(x>threshold for x in vals),"above_fraction":sum(x>threshold for x in vals)/len(vals)}
    return result

def download():
    req=urllib.request.Request(URL,headers={"User-Agent":"FootballAI-Free/1.7 historical research"})
    with urllib.request.urlopen(req,timeout=60) as response:
        chunks=[];size=0
        while True:
            chunk=response.read(1024*1024)
            if not chunk:break
            size+=len(chunk)
            if size>400_000_000:raise ValueError("Archive too large")
            chunks.append(chunk)
    return b"".join(chunks)

def build(raw):
    report={"schema":1,"season":"2017/18","source":DOI,"download":URL,"license":LICENSE,"attribution":ATTR,"sha256":hashlib.sha256(raw).hexdigest(),"leagues":[]}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for country,(name,n,ne) in SPECS.items():
            found=[f for f in z.infolist() if f.filename.rsplit("/",1)[-1]=="events_"+country+".json"]
            if len(found)!=1 or found[0].file_size>350_000_000:raise ValueError("Unexpected archive member")
            with z.open(found[0]) as f:events=json.load(f)
            report["leagues"].append({"league":name,**counts(events,n,ne)})
            del events
    return report

def publish(site,state,refresh=False):
    site=Path(site);state=Path(state);report=None
    if state.exists():
        report=json.loads(state.read_text(encoding="utf-8"))
        if report.get("schema")!=1 or report.get("season")!="2017/18" or len(report.get("leagues",[]))!=5:raise ValueError("Invalid archive")
    elif refresh:
        try:
            report=build(download())
        except (OSError,ValueError,TypeError,KeyError,zipfile.BadZipFile,RuntimeError) as e:
            print("Historical data unavailable:",type(e).__name__)
        if report is not None:
            state.parent.mkdir(parents=True,exist_ok=True)
            tmp=state.with_suffix(".tmp");tmp.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2),encoding="utf-8");tmp.replace(state)
    title="Historisk hörn- och skottstatistik"
    body='<!doctype html><html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+title+'</title><style>body{background:#101b28;color:#f1f5f9;font:15px/1.5 system-ui;margin:0}main{max-width:760px;margin:auto;padding:20px}section{background:#1b2b3c;border:1px solid #34495d;border-radius:14px;padding:16px;margin:15px 0}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:9px 5px;border-bottom:1px solid #34495d}a{color:#8edfc8}p{color:#aec2d2}</style><main><a href="./">← Football AI</a><h1>'+title+'</h1><p>Säsong 2017/18. Historisk forskning, inte aktuella matchprognoser.</p>'
    if report:
        (site/"event-archive.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding="utf-8")
        labels={"corners":"Hörnor","shots":"Skottförsök","fouls":"Registrerade fouls"}
        for l in report["leagues"]:
            body+=f"<section><h2>{html.escape(l['league'])}</h2><p>{l['matches']} matcher · {l['events']} händelser · {l['distinct_player_ids']} spelar-ID</p><table><tr><th>Statistik</th><th>Snitt</th><th>Median</th><th>Andel över gräns</th></tr>"
            for k,v in l["metrics"].items():
                body+=f"<tr><td>{labels[k]}</td><td>{v['mean']:.2f}</td><td>{v['median']}</td><td>{v['above_fraction']*100:.1f} % över {v['threshold']}</td></tr>"
            body+="</table></section>"
        body+='<p><a href="event-archive.json">Sammanställda data (JSON)</a></p>'
    else:body+="<section><p>Datasetet är ännu inte verifierat. Inga statistikvärden visas.</p></section>"
    body+=f'<section><h2>Metod och källa</h2><p>Hörnor: Free Kick/Corner. Skottförsök: Shot, Free kick shot och Penalty. Fouls: eventtypen Foul. Skott på mål beräknas inte. Matchtotaler för båda lagen. Sammanställning av öppna historiska händelsedata, inte en modern matchmodell.</p><p>{html.escape(ATTR)} <a href="{DOI}">Dataset</a> · <a href="{LICENSE}">CC BY 4.0</a>. Bearbetning: aggregering per match och liga.</p></section></main>'
    (site/"event-archive.html").write_text(body,encoding="utf-8")
    index=site/"index.html";s=index.read_text(encoding="utf-8");link='<p style="margin:12px 0"><a href="event-archive.html">Historisk hörn- och skottstatistik</a></p>'
    if "</header>" not in s:raise ValueError("Missing header")
    if link not in s:index.write_text(s.replace("</header>","</header>"+link,1),encoding="utf-8")
    print(json.dumps({"event_archive":{"status":"ok" if report else "unavailable","matches":sum(l["matches"] for l in report["leagues"]) if report else 0,"leagues":[{"league":l["league"],"metrics":l["metrics"]} for l in report["leagues"]] if report else []}},ensure_ascii=False))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",required=True);p.add_argument("--state",required=True);p.add_argument("--refresh",action="store_true");a=p.parse_args();publish(a.site,a.state,a.refresh)
