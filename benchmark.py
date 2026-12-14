"""Paired, prospective model-vs-league-frequency evaluation. Never backfill baselines."""
import argparse, html, json, math
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from prospective import KEYS, NAMES, MODEL, ATTR, LICENSE, moment, check_probs, dump

UK=ZoneInfo("Europe/London")
MARKETS=("1X2","Över/under 1,5","Över/under 2,5","Över/under 3,5","Båda gör mål")
BASELINE="league-frequency-laplace-v1"

def outcomes(goals):
    if not isinstance(goals,list) or len(goals)!=2 or not all(type(v) is int and 0<=v<=30 for v in goals):raise ValueError("Invalid score")
    h,a=goals
    return (int(h>a),int(h==a),int(h<a),int(h+a>1),int(h+a>2),int(h+a>3),int(h>0 and a>0))

def frequency(rows,made):
    day=made.astimezone(UK).date(); counts=[0]*7; n=0
    for row in rows:
        if row["goals"] is None or moment(row["kickoff_utc"]).astimezone(UK).date()>=day:continue
        for i,v in enumerate(outcomes(row["goals"])):counts[i]+=v
        n+=1
    if n<80:return None
    return {"n":n,"probabilities":{k:(counts[i]+1)/(n+(3 if i<3 else 2)) for i,k in enumerate(KEYS)}}

def register(state,ledger,report,snapshots,now):
    if state.get("schema")!=1 or state.get("baseline")!=BASELINE:raise ValueError("Unexpected baseline schema")
    made=moment(report["created_utc"])
    if made>now or now-made>timedelta(hours=1) or moment(report["valid_until"])<=now:raise ValueError("Stale report")
    if report["version"]!=MODEL:raise ValueError("Unexpected model")
    entries=state["entries"]
    for l in report["leagues"]:
        slug=l["slug"];season=l["season"]
        snap=snapshots.get(slug)
        if slug not in NAMES or l["status"]!="ok" or l.get("quality",{}).get("status")!="candidate" or not snap or moment(snap["retrieved_utc"])!=made:continue
        f=frequency(snap["matches"],made)
        if f is None:continue
        eligible={r["id"]:r for r in l["fixtures"]}
        for k,e in ledger["entries"].items():
            if k in entries or e["league"]!=slug or e["season"]!=season or e["model"]!=MODEL or e["status"]!="pending":continue
            if moment(e["forecast_utc"])!=made or not made<=moment(e["registered_utc"])<=now or moment(e["kickoff_utc"])-now<timedelta(minutes=30):continue
            fixture=eligible.get(e["id"])
            if not fixture or moment(fixture["kickoff_utc"])!=moment(e["kickoff_utc"]):continue
            p={key:fixture["probabilities"][key] for key in KEYS}
            if p!=e["probabilities"] or not check_probs(p):raise ValueError("Forecast mismatch")
            entries[k]={"forecast_utc":e["forecast_utc"],"registered_utc":now.isoformat(),"kickoff_utc":e["kickoff_utc"],"league":slug,"season":season,"model":MODEL,"baseline":BASELINE,"n_history":f["n"],"probabilities":dict(f["probabilities"]),"model_probabilities":p}
    return state

def losses(p,y,i):
    if i==0:
        q=[p[k] for k in KEYS[:3]]
        true=y[:3].index(1)
        return sum((v-y[j])**2 for j,v in enumerate(q)),-math.log(max(1e-12,q[true])),int(max(range(3),key=lambda j:q[j])==true)
    k=i+2;q=p[KEYS[k]];v=y[k]
    return (q-v)**2,-math.log(max(1e-12,q if v else 1-q)),int(int(q>=.5)==v)

def summary(state,ledger):
    output=[]
    for slug,name in NAMES.items():
        pairs=[]; pending=0;void=0
        for k,b in state["entries"].items():
            if b["league"]!=slug:continue
            e=ledger["entries"].get(k)
            if not e or e["model"]!=b["model"] or e["forecast_utc"]!=b["forecast_utc"] or e["kickoff_utc"]!=b["kickoff_utc"] or e["probabilities"]!=b["model_probabilities"]:raise ValueError("Frozen record mismatch")
            if e["status"]=="settled":
                pairs.append((e,b,outcomes(e["score"])))
            elif e["status"]=="pending":pending+=1
            else:void+=1
        n=len(pairs);metrics=[]
        for i,label in enumerate(MARKETS):
            a=[0.,0.,0.];b=[0.,0.,0.]
            for e,base,y in pairs:
                for j,v in enumerate(losses(e["probabilities"],y,i)):a[j]+=v
                for j,v in enumerate(losses(base["probabilities"],y,i)):b[j]+=v
            metrics.append({"market":label,"n":n,"model_brier":a[0]/n if n else None,"baseline_brier":b[0]/n if n else None,"brier_difference":(a[0]-b[0])/n if n else None,"model_log_loss":a[1]/n if n else None,"baseline_log_loss":b[1]/n if n else None,"model_accuracy":a[2]/n if n else None,"baseline_accuracy":b[2]/n if n else None})
        output.append({"league":name,"registered":n+pending+void,"settled":n,"pending":pending,"void":void,"without_baseline":sum(e["league"]==slug and k not in state["entries"] for k,e in ledger["entries"].items()),"metrics":metrics})
    return output

def publish(site,state_path,ledger_path,now=None):
    now=now or datetime.now(timezone.utc);site=Path(site);path=Path(state_path)
    state=json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schema":1,"baseline":BASELINE,"attribution":ATTR,"license":LICENSE,"entries":{}}
    ledger=json.loads(Path(ledger_path).read_text(encoding="utf-8"))
    report=json.loads((site/"current-research.json").read_text(encoding="utf-8"))
    snapshots={s:json.loads((site/f"openligadb-{s}.json").read_text(encoding="utf-8")) for s in NAMES if (site/f"openligadb-{s}.json").exists()}
    register(state,ledger,report,snapshots,now)
    result=summary(state,ledger)
    path.parent.mkdir(parents=True,exist_ok=True);dump(path,state);dump(site/"benchmark-ledger.json",state);dump(site/"benchmark-results.json",{"as_of_utc":now.isoformat(),"baseline":BASELINE,"model":MODEL,"leagues":result,"attribution":ATTR,"license":LICENSE})
    fmt=lambda x:"–" if x is None else f"{x:.3f}".replace(".",",")
    body='<!doctype html><html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Football AI – Modelljämförelse</title><style>body{background:#101b28;color:#f1f5f9;font:15px/1.5 system-ui;margin:0}main{max-width:760px;margin:auto;padding:20px}section{background:#1b2b3c;border:1px solid #34495d;border-radius:14px;padding:16px;margin:15px 0}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:9px 5px;border-bottom:1px solid #34495d}a{color:#8edfc8}p{color:#aec2d2}</style><main><a href="./">← Football AI</a><h1>Modell mot baslinje</h1>'
    body+=f"<p>Uppdaterad {html.escape(now.isoformat())} UTC. Lägre Brier och log loss är bättre. Jämförelsen använder endast identiska matcher där både modell och baslinje registrerats före matchstart.</p>"
    for l in result:
        body+=f"<section><h2>{html.escape(l['league'])}</h2><p>{l['settled']} avgjorda jämförelser · {l['pending']} väntar · {l['without_baseline']} äldre prognoser saknar baslinje.</p><div class='scroll'><table><tr><th>Marknad</th><th>N</th><th>Brier AI</th><th>Brier baslinje</th><th>Log loss AI</th><th>Log loss baslinje</th></tr>"
        for m in l["metrics"]:
            body+=f"<tr><td>{html.escape(m['market'])}</td><td>{m['n']}</td><td>{fmt(m['model_brier'])}</td><td>{fmt(m['baseline_brier'])}</td><td>{fmt(m['model_log_loss'])}</td><td>{fmt(m['baseline_log_loss'])}</td></tr>"
        body+="</table></div>"
        body+="<p>För litet underlag för slutsatser.</p>" if l["settled"]<100 else "<p>Beskrivande jämförelse. Ingen automatisk modelländring.</p>"
        body+="</section>"
    body+='<section><h2>Metod</h2><p>Baslinjen använder tidigare utfallsfrekvenser i ligan under innevarande säsong, med Laplace-utjämning och minst 80 matcher. Inga resultat samma dag eller senare används. Baslinjer sparas endast tillsammans med nya prognoser; äldre prognoser fylls inte i i efterhand. Jämförelsen visar inte lönsamhet.</p><p><a href="benchmark-ledger.json">Fryst jämförelseregister</a> · <a href="benchmark-results.json">Alla mätvärden (JSON)</a></p><p>Data: <a href="https://www.openligadb.de/en/license">OpenLigaDB</a> (<a href="https://opendatacommons.org/licenses/odbl/1-0/">ODbL 1.0</a>).</p></section></main></html>'
    (site/"benchmark.html").write_text(body,encoding="utf-8")
    index=site/"index.html";s=index.read_text(encoding="utf-8");link='<p style="margin:12px 0"><a href="benchmark.html">Jämför AI med statistisk baslinje</a></p>'
    if "</header>" not in s:raise ValueError("Missing header")
    if link not in s:index.write_text(s.replace("</header>","</header>"+link,1),encoding="utf-8")
    print(json.dumps({"benchmark":[{k:l[k] for k in ("league","registered","settled","pending","void","without_baseline")} for l in result]},ensure_ascii=False))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",required=True);p.add_argument("--state",required=True);p.add_argument("--ledger",required=True);a=p.parse_args();publish(a.site,a.state,a.ledger)
