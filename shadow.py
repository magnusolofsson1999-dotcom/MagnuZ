"""Shadow model: fixed 75% Poisson / 25% league baseline. Never changes production."""
import argparse, html, json, math
from datetime import datetime, timezone, timedelta
from pathlib import Path
from collections import defaultdict
from statistics import mean, stdev
from benchmark import losses, outcomes, MARKETS, BASELINE
from prospective import KEYS, NAMES, MODEL, ATTR, LICENSE, moment, check_probs, dump

CANDIDATE="blend-75-25-v1"
MIN_N=100
MIN_DAYS=20
MIN_SPAN=120

def register(state,benchmark,ledger,now):
    if state.get("candidate")!=CANDIDATE or state.get("schema")!=1:raise ValueError("Wrong shadow schema")
    for k,b in benchmark["entries"].items():
        if k in state["entries"]:continue
        e=ledger["entries"].get(k)
        if not e or e["status"]!="pending" or b["model"]!=MODEL or b["baseline"]!=BASELINE:continue
        if e["forecast_utc"]!=b["forecast_utc"] or e["kickoff_utc"]!=b["kickoff_utc"] or e["probabilities"]!=b["model_probabilities"]:raise ValueError("Mismatch")
        if not moment(b["forecast_utc"])<=moment(b["registered_utc"])<=now or now-moment(b["registered_utc"])>timedelta(minutes=10) or moment(b["kickoff_utc"])-now<timedelta(minutes=30):continue
        p=b["model_probabilities"];q=b["probabilities"]
        if not check_probs(p) or not check_probs(q):raise ValueError("Invalid input probabilities")
        blended={x:.75*p[x]+.25*q[x] for x in KEYS}
        if not check_probs(blended):raise ValueError("Invalid blend")
        state["entries"][k]={"league":b["league"],"model":MODEL,"candidate":CANDIDATE,"forecast_utc":b["forecast_utc"],"registered_utc":now.isoformat(),"kickoff_utc":b["kickoff_utc"],"production":dict(p),"shadow":blended}
    return state

def gate(pairs):
    """Descriptive conservative review gate, never automatic promotion."""
    days=defaultdict(list)
    for e,s,y in pairs:
        d=moment(e["kickoff_utc"]).date()
        a=losses(s["production"],y,0);b=losses(s["shadow"],y,0)
        days[d].append((b[0]-a[0],b[1]-a[1]))
    span=(max(days)-min(days)).days if days else 0
    result={"n":len(pairs),"matchdays":len(days),"span_days":span,"status":"collecting","upper_brier":None,"upper_log_loss":None}
    if len(pairs)<MIN_N or len(days)<MIN_DAYS or span<MIN_SPAN:return result
    # Matchday-level means; conservative normal approximation, descriptive only.
    upper=[]
    for j in (0,1):
        vals=[mean(v[j] for v in group) for group in days.values()]
        upper.append(mean(vals)+2.58*stdev(vals)/math.sqrt(len(vals)))
    result.update(upper_brier=upper[0],upper_log_loss=upper[1])
    result["status"]="review_eligible" if max(upper)<0 else "retain_production"
    return result

def summarize(state,ledger):
    output=[]
    for slug,name in NAMES.items():
        pairs=[];pending=0;void=0
        for k,s in state["entries"].items():
            if s["league"]!=slug:continue
            e=ledger["entries"].get(k)
            if not e or e["model"]!=s["model"] or e["forecast_utc"]!=s["forecast_utc"] or e["kickoff_utc"]!=s["kickoff_utc"] or e["probabilities"]!=s["production"]:raise ValueError("Frozen record mismatch")
            if e["status"]=="settled":pairs.append((e,s,outcomes(e["score"])))
            elif e["status"]=="pending":pending+=1
            else:void+=1
        metrics=[];n=len(pairs)
        for i,label in enumerate(MARKETS):
            a=[0.,0.];b=[0.,0.]
            for _,s,y in pairs:
                for j,v in enumerate(losses(s["production"],y,i)[:2]):a[j]+=v
                for j,v in enumerate(losses(s["shadow"],y,i)[:2]):b[j]+=v
            metrics.append({"market":label,"n":n,"production_brier":a[0]/n if n else None,"shadow_brier":b[0]/n if n else None,"production_log_loss":a[1]/n if n else None,"shadow_log_loss":b[1]/n if n else None})
        output.append({"league":name,"registered":n+pending+void,"settled":n,"pending":pending,"void":void,"gate":gate(pairs),"metrics":metrics})
    return output

def publish(site,state_path,benchmark_path,ledger_path,now=None):
    now=now or datetime.now(timezone.utc);site=Path(site);path=Path(state_path)
    state=json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schema":1,"candidate":CANDIDATE,"attribution":ATTR,"license":LICENSE,"entries":{}}
    benchmark=json.loads(Path(benchmark_path).read_text(encoding="utf-8"));ledger=json.loads(Path(ledger_path).read_text(encoding="utf-8"))
    register(state,benchmark,ledger,now);result=summarize(state,ledger)
    path.parent.mkdir(parents=True,exist_ok=True);dump(path,state);dump(site/"shadow-ledger.json",state);dump(site/"shadow-results.json",{"as_of_utc":now.isoformat(),"candidate":CANDIDATE,"production":MODEL,"leagues":result,"attribution":ATTR,"license":LICENSE})
    fmt=lambda x:"–" if x is None else f"{x:.3f}".replace(".",",")
    body='<!doctype html><html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Football AI – Modelltest</title><style>body{background:#101b28;color:#f1f5f9;font:15px/1.5 system-ui;margin:0}main{max-width:760px;margin:auto;padding:20px}section{background:#1b2b3c;border:1px solid #34495d;border-radius:14px;padding:16px;margin:15px 0}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:9px 5px;border-bottom:1px solid #34495d}a{color:#8edfc8}p{color:#aec2d2}</style><main><a href="./">← Football AI</a><h1>Parallellt modelltest</h1><p>Fast kandidat: 75 % Poisson och 25 % ligafrekvens. Påverkar inte den aktiva modellen.</p>'
    for l in result:
        g=l["gate"];status={"collecting":"Samlar testunderlag","review_eligible":"Möjlig för manuell granskning","retain_production":"Behåll huvudmodellen"}[g["status"]]
        body+=f"<section><h2>{html.escape(l['league'])}</h2><p>{l['settled']} avgjorda · {l['pending']} väntar · {l['void']} uteslutna</p><p>{status}. {g['n']}/{MIN_N} matcher, {g['matchdays']}/{MIN_DAYS} matchdagar, {g['span_days']}/{MIN_SPAN} dagar.</p><div class='scroll'><table><tr><th>Marknad</th><th>N</th><th>Brier huvud</th><th>Brier kandidat</th><th>Log loss huvud</th><th>Log loss kandidat</th></tr>"
        for m in l["metrics"]:body+=f"<tr><td>{html.escape(m['market'])}</td><td>{m['n']}</td><td>{fmt(m['production_brier'])}</td><td>{fmt(m['shadow_brier'])}</td><td>{fmt(m['production_log_loss'])}</td><td>{fmt(m['shadow_log_loss'])}</td></tr>"
        body+="</table></div></section>"
    body+='<section><h2>Granskningsregler</h2><p>Endast nya, tidsstämplade prognoser. Minst 100 avgjorda matcher, 20 UTC-matchdagar och 120 dagars tidsspann per liga. För 1X2 krävs negativ övre approximativ osäkerhetsgräns för både Brier och log loss, beräknad på matchdagsmedelvärden. Upprepade kontroller och beroenden innebär att detta inte är ett formellt signifikanstest. Ingen automatisk modellväxling och inga lönsamhetsmått.</p><p><a href="shadow-ledger.json">Fryst testregister</a> · <a href="shadow-results.json">Mätvärden</a></p><p>Data: <a href="https://www.openligadb.de/en/license">OpenLigaDB</a> (<a href="https://opendatacommons.org/licenses/odbl/1-0/">ODbL 1.0</a>).</p></section></main></html>'
    (site/"shadow.html").write_text(body,encoding="utf-8")
    index=site/"index.html";s=index.read_text(encoding="utf-8");link='<p style="margin:12px 0"><a href="shadow.html">Parallellt modelltest</a></p>'
    if "</header>" not in s:raise ValueError("Missing header")
    if link not in s:index.write_text(s.replace("</header>","</header>"+link,1),encoding="utf-8")
    print(json.dumps({"shadow":[{k:l[k] for k in ("league","registered","settled","pending","gate")} for l in result]},ensure_ascii=False))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",required=True);p.add_argument("--state",required=True);p.add_argument("--benchmark",required=True);p.add_argument("--ledger",required=True);a=p.parse_args();publish(a.site,a.state,a.benchmark,a.ledger)
