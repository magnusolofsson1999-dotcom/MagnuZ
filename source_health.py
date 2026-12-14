"""Publish data-quality diagnostics only. No odds, credentials or new predictions."""
import argparse, html, json, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from league_registry import LEAGUES

URL = "https://api.openligadb.de/getmatchdata/bl1/"
UK = ZoneInfo("Europe/London")

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent":"FootballAI-Free/1.2 (+https://github.com/magnusolofsson1999-dotcom/MagnuZ/issues)","Accept":"application/json"})
    with urllib.request.urlopen(req, timeout=15) as response:
        body = response.read(4000001)
    if len(body)>4000000: raise ValueError("Svar för stort")
    return json.loads(body)

def assess(data, today, expected=306):
    if not isinstance(data,list) or not data: raise ValueError("Tom eller ogiltig matchlista")
    seen=set(); done=[]; missing=0; future=0
    for m in data:
        mid=m["matchID"]
        if type(mid) is not int or mid in seen: raise ValueError("Ogiltigt eller duplicerat match-ID")
        seen.add(mid)
        dt=datetime.fromisoformat(m["matchDateTimeUTC"].replace("Z","+00:00"))
        if dt.tzinfo is None: raise ValueError("UTC-tidzon saknas")
        day=dt.astimezone(UK).date()
        if type(m["matchIsFinished"]) is not bool: raise ValueError("Ogiltig matchstatus")
        if m["matchIsFinished"]:
            scores=[s for s in m["matchResults"] if s.get("resultTypeID")==2]
            if len(scores)!=1 or not all(type(scores[0].get(k)) is int and 0<=scores[0][k]<=30 for k in ("pointsTeam1","pointsTeam2")): raise ValueError("Slutresultat saknas eller är ogiltigt")
            if day>today: raise ValueError("Framtida match markerad som färdig")
            if day<today: done.append(day)
        elif day<today: missing+=1
        elif today<day<=today+timedelta(days=7): future+=1
    latest=max(done,default=None)
    return {"results":len(done),"latest":str(latest) if latest else None,"missing_past":missing,"fixtures_next_7_days":future,"status":"candidate" if latest and (today-latest).days<=7 and missing==0 and len(data)==expected else "blocked"}

def probe(today, getter=fetch, slug="bl1", expected=306):
    season=today.year if today.month>=7 else today.year-1
    try: return assess(getter("https://api.openligadb.de/getmatchdata/"+slug+"/"+str(season)),today,expected)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError): return {"status":"unavailable"}

def publish(report_path,site,today=None,getter=fetch):
    today=today or datetime.now(timezone.utc).astimezone(UK).date()
    site=Path(site); report_path=Path(report_path)
    try: raw=json.loads(report_path.read_text())
    except (OSError,ValueError): raw={}
    leagues=[]
    for league,v in raw.get("leagues",{}).items():
        if league not in ("E0","D1","SP1","I1","F1"):continue
        leagues.append({"league":league,"latest":v.get("latest"),"blocked":bool(v.get("blocked")),"reasons":[str(x) for x in v.get("reasons",[])]})
    result={"day":str(today),"openfootball":{"status":raw.get("status","unavailable"),"history":raw.get("history"),"leagues":leagues},"openligadb":probe(today,getter),"openligadb_pl":probe(today,getter,"pl",380),"odds":"not_connected","additional_leagues":[{"slug":slug,"league":name,**probe(today,getter,slug,expected)} for slug,name,expected,_ in LEAGUES if slug not in ("pl","bl1")]}
    (site/"data-health.json").write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    esc=lambda x:html.escape(str(x if x is not None else "–"))
    table="".join("<tr><td>"+esc(x["league"])+"</td><td>"+esc(x["latest"])+"</td><td>"+esc("; ".join(x["reasons"]) or "Godkänd")+"</td></tr>" for x in leagues)
    a=result["openligadb"]
    status={"candidate":"Källdata godkänd – prognoser kräver modellkontroll","blocked":"Datakontroll underkänd","unavailable":"Kunde inte verifieras"}[a["status"]]
    page='''<!doctype html><html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Football AI – Datakvalitet</title><style>body{background:#101b28;color:#f1f5f9;font:16px/1.55 system-ui;margin:0}main{max-width:760px;margin:auto;padding:20px}section{background:#1b2b3c;border:1px solid #34495d;border-radius:14px;padding:16px;margin:15px 0}a{color:#8edfc8}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:9px 5px;border-bottom:1px solid #34495d;overflow-wrap:anywhere}small{color:#aec2d2}</style><main><a href="./">← Football AI</a><h1>Datakvalitet</h1>'''
    page+=f"<p>Kontrolldatum: {esc(today)}</p><section><h2>OpenFootball – aktiv datakälla</h2><p>Status: {esc(raw.get('status','unavailable'))} · Historiska resultat: {esc(raw.get('history'))}</p><table><tr><th>Liga</th><th>Senaste resultat</th><th>Kontroll</th></tr>{table}</table><p><a href='https://github.com/openfootball/football.json'>OpenFootball (CC0)</a></p></section>"
    page+=f"<section><h2>OpenLigaDB – Bundesliga</h2><p>{esc(status)}</p><p>Senaste resultat: {esc(a.get('latest'))}<br>Avslutade matcher: {esc(a.get('results'))}<br>Tidigare matcher utan slutresultat: {esc(a.get('missing_past'))}<br>Kommande 7 dagar: {esc(a.get('fixtures_next_7_days'))}</p><p>Data: <a href='https://www.openligadb.de/en/license'>OpenLigaDB (ODbL 1.0)</a>. Datakontroll. Prognosmotorn kontrollerar även matchidentiteter och historik.</p></section><section><h2>Odds</h2><p>Ingen oddsfeed ansluten. Ingen verifierad lönsamhet.</p></section></main></html>"
    pl=result["openligadb_pl"]
    pl_status={"candidate":"Källdata godkänd – prognoser kräver modellkontroll","blocked":"Datakontroll underkänd","unavailable":"Kunde inte verifieras"}[pl["status"]]
    block=f"<section><h2>OpenLigaDB – Premier League</h2><p>{esc(pl_status)}</p><p>Senaste resultat: {esc(pl.get('latest'))}<br>Avslutade matcher: {esc(pl.get('results'))}<br>Tidigare matcher utan slutresultat: {esc(pl.get('missing_past'))}<br>Kommande 7 dagar: {esc(pl.get('fixtures_next_7_days'))}</p><p>Data: <a href='https://www.openligadb.de/en/license'>OpenLigaDB (ODbL 1.0)</a>. Datakontroll. Prognosmotorn gör ytterligare validering.</p></section>"
    page=page.replace("<section><h2>Odds</h2>",block+"<section><h2>Odds</h2>",1)
    extra=""
    for l in result["additional_leagues"]:
        s={"candidate":"Källdata godkänd","blocked":"Datakontroll underkänd","unavailable":"Kunde inte verifieras"}[l["status"]]
        extra+=f"<section><h2>OpenLigaDB – {esc(l['league'])}</h2><p>{esc(s)}</p><p>Senaste resultat: {esc(l.get('latest'))}<br>Avslutade matcher: {esc(l.get('results'))}<br>Tidigare matcher utan slutresultat: {esc(l.get('missing_past'))}<br>Kommande 7 dagar: {esc(l.get('fixtures_next_7_days'))}</p><p>Datakälla: OpenLigaDB (ODbL 1.0).</p></section>"
    page=page.replace("<section><h2>Odds</h2>",extra+"<section><h2>Odds</h2>",1)
    (site/"data-health.html").write_text(page,encoding="utf-8")
    index=site/"index.html"; body=index.read_text(encoding="utf-8")
    link='<p style="margin:12px 0"><a href="data-health.html">Se senaste datakvalitetskontrollen</a></p>'
    if link not in body:
        if "</header>" not in body:raise ValueError("Appens huvud saknas")
        index.write_text(body.replace("</header>","</header>"+link,1),encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--report",required=True);p.add_argument("--site",required=True);a=p.parse_args()
    publish(a.report,a.site)
