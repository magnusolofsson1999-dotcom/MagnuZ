"""Prospective research tracking. Freeze the first eligible forecast per match."""
import argparse, html, json, math
from datetime import datetime, timezone, timedelta
from pathlib import Path

KEYS=("home_win","draw","away_win","over_1_5","over_2_5","over_3_5","btts")
ATTR="OpenLigaDB (ODbL 1.0), https://www.openligadb.de/en/license"
LICENSE="https://opendatacommons.org/licenses/odbl/1-0/"
NAMES={"pl":"Premier League","bl1":"Bundesliga"}
MODEL="1.3"

def moment(value):
    d=datetime.fromisoformat(value)
    if d.tzinfo is None: raise ValueError("Timezone missing")
    return d.astimezone(timezone.utc)

def check_probs(p):
    return isinstance(p,dict) and all(type(p.get(k)) in (int,float) and math.isfinite(p[k]) and 0<=p[k]<=1 for k in KEYS) and abs(sum(p[k] for k in KEYS[:3])-1)<1e-5 and p["over_1_5"]>=p["over_2_5"]>=p["over_3_5"]

def key(slug,season,mid):
    if slug not in NAMES or type(season) is not int or type(mid) is not int:raise ValueError("Invalid fixture key")
    return f"{slug}:{season}:{mid}"

def update(ledger,report,snapshots,now):
    if not isinstance(ledger,dict) or not isinstance(ledger.get("entries"),dict):raise ValueError("Invalid ledger")
    entries=ledger["entries"]; made=moment(report["created_utc"])
    if made>now or now-made>timedelta(hours=1) or moment(report["valid_until"])<=now:
        raise ValueError("Research report expired or future")
    if report["version"]!=MODEL:raise ValueError("Unexpected model version")
    for league in report["leagues"]:
        slug=league["slug"];season=league["season"]
        if slug not in NAMES:raise ValueError("Unexpected league")
        snapshot=snapshots.get(slug)
        if not snapshot or moment(snapshot["retrieved_utc"])!=made:continue
        quality=league.get("quality",{})
        if quality.get("status")!="candidate":continue
        rows={}
        for r in snapshot["matches"]:
            k=key(slug,season,r["id"])
            if k in rows:raise ValueError("Duplicate fixture")
            rows[k]=r
        for k,e in entries.items():
            r=rows.get(k)
            if r is None or e.get("status")=="void":continue
            if moment(r["kickoff_utc"])!=moment(e["kickoff_utc"]) or r["home_id"]!=e["home_id"] or r["away_id"]!=e["away_id"]:
                e["status"]="void";e["reason"]="Fixture identity or kickoff changed";e.pop("score",None);continue
            if r["goals"] is not None and moment(r["kickoff_utc"])<made:
                g=r["goals"]
                if not isinstance(g,list) or len(g)!=2 or not all(type(v) is int and 0<=v<=30 for v in g):raise ValueError("Bad score")
                if e.get("score")!=g or e.get("status")!="settled":
                    e["score"]=g;e["status"]="settled";e["settled_utc"]=made.isoformat()
            elif e.get("status")=="settled":
                e["status"]="pending";e.pop("score",None);e.pop("settled_utc",None)
        if league["status"]!="ok":continue
        for fixture in league["fixtures"]:
            k=key(slug,season,fixture["id"]);r=rows.get(k)
            if k in entries or not r or r["goals"] is not None:continue
            kickoff=moment(fixture["kickoff_utc"])
            if kickoff!=moment(r["kickoff_utc"]) or kickoff<=now or kickoff-made<timedelta(hours=1):continue
            p=fixture["probabilities"]
            if not check_probs(p):raise ValueError("Invalid forecast")
            entries[k]={"league":slug,"season":season,"id":fixture["id"],"home":r["home"],"away":r["away"],"home_id":r["home_id"],"away_id":r["away_id"],"kickoff_utc":kickoff.isoformat(),"forecast_utc":made.isoformat(),"registered_utc":now.isoformat(),"model":MODEL,"probabilities":{k:p[k] for k in KEYS},"status":"pending"}
    return ledger

def summary(ledger):
    output=[]
    for slug,name in NAMES.items():
        subset=[e for e in ledger["entries"].values() if e["league"]==slug and e["model"]==MODEL]
        settled=[e for e in subset if e["status"]=="settled"]
        n=len(settled); metrics=[]
        for i,label in enumerate(("1X2","Över/under 1,5","Över/under 2,5","Över/under 3,5","Båda gör mål")):
            correct=0;brier=0
            for e in settled:
                h,a=e["score"];p=e["probabilities"]
                if i==0:
                    y=0 if h>a else 1 if h==a else 2
                    ps=[p[k] for k in KEYS[:3]]
                    correct+=int(max(range(3),key=lambda j:ps[j])==y)
                    brier+=sum((v-int(j==y))**2 for j,v in enumerate(ps))
                else:
                    y=int(h+a>i) if i<=3 else int(h>0 and a>0)
                    q=p[KEYS[i+2]]
                    correct+=int(int(q>=.5)==y);brier+=(q-y)**2
            metrics.append({"market":label,"n":n,"correct":correct,"accuracy":correct/n if n else None,"brier":brier/n if n else None})
        output.append({"league":name,"registered":len(subset),"pending":sum(e["status"]=="pending" for e in subset),"settled":n,"void":sum(e["status"]=="void" for e in subset),"metrics":metrics})
    return output

def dump(path,obj):
    tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2),encoding="utf-8");tmp.replace(path)

def publish(site,state,now=None):
    now=now or datetime.now(timezone.utc);site=Path(site);state=Path(state)
    state.parent.mkdir(parents=True,exist_ok=True)
    ledger=json.loads(state.read_text(encoding="utf-8")) if state.exists() else {"schema":1,"attribution":ATTR,"license":LICENSE,"entries":{}}
    report=json.loads((site/"current-research.json").read_text(encoding="utf-8"))
    snapshots={slug:json.loads((site/f"openligadb-{slug}.json").read_text(encoding="utf-8")) for slug in NAMES if (site/f"openligadb-{slug}.json").exists()}
    update(ledger,report,snapshots,now)
    dump(state,ledger);dump(site/"prospective-ledger.json",ledger)
    result=summary(ledger);dump(site/"prospective-results.json",{"as_of_utc":now.isoformat(),"model":MODEL,"leagues":result,"attribution":ATTR,"license":LICENSE})
    esc=lambda x:html.escape(str(x))
    body='<!doctype html><html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Football AI – Löpande utvärdering</title><style>body{background:#101b28;color:#f1f5f9;font:15px/1.5 system-ui;margin:0}main{max-width:760px;margin:auto;padding:20px}section{background:#1b2b3c;border:1px solid #34495d;border-radius:14px;padding:16px;margin:15px 0}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:9px 5px;border-bottom:1px solid #34495d}a{color:#8edfc8}p{color:#aec2d2}</style><main><a href="./">← Football AI</a><h1>Löpande utvärdering</h1>'
    body+=f"<p>Uppdaterad {esc(now.isoformat())} UTC. Modell {MODEL}. Första prognosen per match låses före avspark. Ändrad avspark eller matchidentitet utesluts. Registrering är inte bevis på tidigare lyckad webbpublicering.</p>"
    for l in result:
        body+=f"<section><h2>{esc(l['league'])}</h2><p>{l['registered']} registrerade · {l['settled']} avgjorda · {l['pending']} väntar · {l['void']} uteslutna</p><table><tr><th>Marknad</th><th>N</th><th>Träff</th><th>Brier</th></tr>"
        for m in l["metrics"]:
            acc="–" if m["accuracy"] is None else f'{m["accuracy"]*100:.1f} %'
            br="–" if m["brier"] is None else f'{m["brier"]:.3f}'
            body+=f"<tr><td>{esc(m['market'])}</td><td>{m['n']}</td><td>{acc}</td><td>{br}</td></tr>"
        body+="</table></section>"
    body+='<section><h2>Metod och begränsningar</h2><p>Träff mäts vid högsta sannolikhet för 1X2 och 50 % gräns för binära utfall. Brier: lägre är bättre. En liten datamängd räcker inte för slutsatser. Inga odds, insatser eller lönsamhetsmått.</p><p><a href="prospective-ledger.json">Prognosregister (JSON)</a> · <a href="prospective-results.json">Mätvärden (JSON)</a></p><p>Data: <a href="https://www.openligadb.de/en/license">OpenLigaDB</a> (<a href="https://opendatacommons.org/licenses/odbl/1-0/">ODbL 1.0</a>). Normaliserade källor finns i aktuell prognosrapport.</p></section></main></html>'
    (site/"prospective-results.html").write_text(body,encoding="utf-8")
    index=site/"index.html";s=index.read_text(encoding="utf-8")
    link='<p style="margin:12px 0"><a href="prospective-results.html">Följ AI:ns faktiska träffsäkerhet</a></p>'
    if "</header>" not in s:raise ValueError("Missing header")
    if link not in s:index.write_text(s.replace("</header>","</header>"+link,1),encoding="utf-8")
    print(json.dumps({"prospective":[{k:l[k] for k in ("league","registered","pending","settled","void")} for l in result]},ensure_ascii=False))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",required=True);p.add_argument("--state",required=True);a=p.parse_args();publish(a.site,a.state)
