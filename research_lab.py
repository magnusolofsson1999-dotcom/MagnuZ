"""Research laboratory: chronological replay and prospective uncertainty, kept separate."""
import argparse, html, json, random
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import mean
from benchmark import frequency, losses, outcomes, MARKETS, BASELINE
from current_research import probability, UK
from prospective import NAMES, MODEL, KEYS, ATTR, LICENSE, check_probs, moment, dump
from mobile_home import decorate

MIN_PAIRS=100
MIN_DAYS=20
MIN_SPAN=120
BOOTSTRAPS=1000

def metrics(pairs):
    result=[]
    for i,label in enumerate(MARKETS):
        n=len(pairs)
        a=[losses(p,y,i) for _,p,q,y in pairs]
        b=[losses(q,y,i) for _,p,q,y in pairs]
        result.append({"market":label,"n":n,"model_brier":mean(x[0] for x in a) if n else None,"baseline_brier":mean(x[0] for x in b) if n else None,"model_log_loss":mean(x[1] for x in a) if n else None,"baseline_log_loss":mean(x[1] for x in b) if n else None,"model_accuracy":mean(x[2] for x in a) if n else None,"baseline_accuracy":mean(x[2] for x in b) if n else None})
    return result

def replay(rows,as_of):
    """Fixed one-day-before-match origin; use only results from earlier London dates."""
    seen=set();pairs=[];eligible=0
    day=str(as_of.astimezone(UK).date())
    for r in sorted(rows,key=lambda x:(x["day"],x["id"])):
        if r["id"] in seen:raise ValueError("Duplicate replay match")
        seen.add(r["id"])
        kickoff=moment(r["kickoff_utc"])
        if r["day"]!=str(kickoff.astimezone(UK).date()):raise ValueError("Replay date mismatch")
        if r["goals"] is None or r["day"]>=day:continue
        y=outcomes(r["goals"]);eligible+=1
        origin=kickoff.astimezone(UK).date()-timedelta(days=1)
        made=datetime.combine(origin,datetime.min.time(),tzinfo=UK)
        p=probability(rows,r,str(origin))
        base=frequency(rows,made)
        if p is None or base is None:continue
        p={k:p[k] for k in KEYS};q=base["probabilities"]
        if not check_probs(p) or not check_probs(q):raise ValueError("Invalid replay probabilities")
        pairs.append((r["day"],p,q,y))
    return {"finished":eligible,"evaluated":len(pairs),"excluded":eligible-len(pairs),"matchdays":len({x[0] for x in pairs}),"metrics":metrics(pairs)}

def paired(ledger,baseline,slug):
    pairs=[]
    for key,b in baseline["entries"].items():
        if b["league"]!=slug:continue
        e=ledger["entries"].get(key)
        if not e or e["league"]!=slug or e["model"]!=MODEL or b["model"]!=MODEL or b["baseline"]!=BASELINE or e["forecast_utc"]!=b["forecast_utc"] or e["kickoff_utc"]!=b["kickoff_utc"] or e["probabilities"]!=b["model_probabilities"]:raise ValueError("Prospective pair mismatch")
        if e["status"]!="settled":continue
        kickoff=moment(e["kickoff_utc"])
        if not moment(e["forecast_utc"])<=moment(e["registered_utc"])<kickoff or not moment(b["forecast_utc"])<=moment(b["registered_utc"])<kickoff or moment(e["settled_utc"])<=kickoff:raise ValueError("Invalid paired chronology")
        if not check_probs(e["probabilities"]) or not check_probs(b["probabilities"]):raise ValueError("Invalid paired probability")
        pairs.append((str(kickoff.astimezone(UK).date()),e["probabilities"],b["probabilities"],outcomes(e["score"])))
    return pairs

def uncertainty(pairs):
    groups=defaultdict(list)
    for day,p,q,y in pairs:
        a,b=losses(p,y,0),losses(q,y,0)
        groups[day].append((a[0]-b[0],a[1]-b[1]))
    days=sorted(groups);span=(datetime.fromisoformat(days[-1])-datetime.fromisoformat(days[0])).days if days else 0
    out={"n":len(pairs),"matchdays":len(days),"span_days":span,"status":"collecting","brier_ci":None,"log_loss_ci":None}
    if len(pairs)<MIN_PAIRS or len(days)<MIN_DAYS or span<MIN_SPAN:return out
    # Resample entire London matchdays, preserving within-day dependence.
    sums=[(len(groups[d]),sum(x[0] for x in groups[d]),sum(x[1] for x in groups[d])) for d in days]
    rng=random.Random(100);samples=[[],[]]
    for _ in range(BOOTSTRAPS):
        selected=rng.choices(sums,k=len(sums));n=sum(x[0] for x in selected)
        for i in range(2):samples[i].append(sum(x[i+1] for x in selected)/n)
    for i,key in enumerate(("brier_ci","log_loss_ci")):
        v=sorted(samples[i]);out[key]=[v[24],v[974]]
    out["status"]="descriptive"
    return out

def build(current,snapshots,ledger,baseline,now):
    made=moment(current["created_utc"])
    if current["version"]!=MODEL or made>now or now-made>timedelta(hours=1) or moment(current["valid_until"])<=now:raise ValueError("Invalid current report")
    if baseline.get("baseline")!=BASELINE:raise ValueError("Invalid baseline")
    source={l["slug"]:l for l in current["leagues"]}
    if set(source)!=set(NAMES) or len(current["leagues"])!=len(NAMES):raise ValueError("League coverage mismatch")
    leagues=[]
    for slug,name in NAMES.items():
        l=source[slug];snap=snapshots.get(slug)
        hist=None
        if l.get("quality",{} ) and l["quality"].get("status")=="candidate" and l["status"] in ("ok","no_eligible_fixtures") and snap and moment(snap["retrieved_utc"])==made and snap.get("source")==l.get("source"):
            hist=replay(snap["matches"],made)
        entries=[e for e in ledger["entries"].values() if e["league"]==slug and e["model"]==MODEL]
        p=paired(ledger,baseline,slug)
        leagues.append({"league":name,"slug":slug,"source_status":l["status"],"historical":hist,"registered":len(entries),"settled":sum(e["status"]=="settled" for e in entries),"paired":len(p),"prospective_metrics":metrics(p),"uncertainty":uncertainty(p)})
    return {"version":"10.0","generated_utc":now.isoformat(),"analysis_utc":made.isoformat(),"model":MODEL,"baseline":BASELINE,"method":"fixed one-day-prior retrospective replay; no model promotion","leagues":leagues,"attribution":ATTR,"license":LICENSE,"odds":"not_connected","verified_profitability":False}

def publish(site,ledger_path,benchmark_path):
    site=Path(site);read=lambda p:json.loads(Path(p).read_text(encoding="utf-8"))
    report=build(read(site/"current-research.json"),{s:read(site/f"openligadb-{s}.json") for s in NAMES if (site/f"openligadb-{s}.json").exists()},read(ledger_path),read(benchmark_path),datetime.now(timezone.utc))
    dump(site/"research-lab.json",report)
    f=lambda x:"–" if x is None else f"{x:.3f}".replace(".",",")
    esc=html.escape
    def table(ms):
        t="<div class='scroll'><table><tr><th>Marknad</th><th>N</th><th>Brier AI</th><th>Brier baslinje</th><th>Log loss AI</th><th>Log loss baslinje</th></tr>"
        for m in ms:t+=f"<tr><td>{esc(m['market'])}</td><td>{m['n']}</td><td>{f(m['model_brier'])}</td><td>{f(m['baseline_brier'])}</td><td>{f(m['model_log_loss'])}</td><td>{f(m['baseline_log_loss'])}</td></tr>"
        return t+"</table></div>"
    body='<!doctype html><html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Football AI 10.0 – Analyslaboratorium</title><style>body{background:#101b28;color:#f1f5f9;font:15px/1.5 system-ui;margin:0}main{max-width:850px;margin:auto;padding:20px}section{background:#1b2b3c;border:1px solid #34495d;border-radius:14px;padding:16px;margin:15px 0}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:9px 5px;border-bottom:1px solid #34495d;white-space:nowrap}a{color:#8edfc8}p{color:#aec2d2}</style><main><a href="./">← Football AI</a><h1>Analyslaboratorium 10.0</h1><p>Historiska tester och oberoende framtida utvärdering hålls separat. Ingen automatisk modellväxling och ingen verifierad lönsamhet.</p>'
    for l in report["leagues"]:
        body+=f"<section><h2>{esc(l['league'])}</h2><h3>Historiskt återspel</h3>"
        h=l["historical"]
        if h is None:body+="<p>Ingen godkänd aktuell källdatabas för återspel.</p>"
        else:body+=f"<p>{h['evaluated']} av {h['finished']} avslutade matcher kan testas. {h['excluded']} saknar tillräcklig tidigare historik.</p>"+table(h["metrics"])
        u=l["uncertainty"]
        body+=f"<h3>Förhandsregistrerad utvärdering</h3><p>{l['registered']} registrerade, {l['settled']} avgjorda, {l['paired']} avgjorda parade jämförelser.</p>"+table(l["prospective_metrics"])
        body+=f"<p>Underlag: {u['n']}/{MIN_PAIRS} jämförelser, {u['matchdays']}/{MIN_DAYS} matchdagar, {u['span_days']}/{MIN_SPAN} dagar.</p>"
        if u["status"]=="descriptive":body+=f"<p>1X2: illustrativt 95 % bootstrapintervall för AI minus baslinje: Brier {f(u['brier_ci'][0])} till {f(u['brier_ci'][1])}; log loss {f(u['log_loss_ci'][0])} till {f(u['log_loss_ci'][1])}.</p>"
        else:body+="<p>Otillräckligt underlag för osäkerhetsintervall.</p>"
        body+="</section>"
    body+='<section><h2>Metod</h2><p>Historiska tester återspelar den fasta modellen dagen före varje match, med endast tidigare London-datum i träningsunderlaget. Resultat kan ha korrigerats efteråt. Dessa återspel är inte verkligt tidsstämplade framtidsprognoser och får inte användas som bevis för framtida prestanda. Bootstrapintervall för verkliga parade prognoser resamplar hela matchdagar; beroenden mellan dagar och upprepade kontroller kan fortfarande påverka intervallen. Lägre Brier och log loss är bättre.</p><p><a href="calibration.html">Kalibreringsrapport</a> · <a href="research-lab.json">Mätvärden (JSON)</a></p><p>Data: <a href="https://www.openligadb.de/en/license">OpenLigaDB</a> (<a href="https://opendatacommons.org/licenses/odbl/1-0/">ODbL 1.0</a>).</p></section></main></html>'
    (site/"research-lab.html").write_text(decorate(body,""),encoding="utf-8")
    index=site/"index.html";s=index.read_text(encoding="utf-8");anchor='<h2>Matchanalys och utvärdering</h2>'
    if anchor not in s:raise ValueError("Missing laboratory link anchor")
    index.write_text(s.replace(anchor,anchor+'<p><a href="research-lab.html">Analyslaboratorium 10.0 – historiskt återspel och osäkerhet</a></p>',1),encoding="utf-8")
    print(json.dumps({"research_lab":[{"league":l["league"],"replayed":l["historical"]["evaluated"] if l["historical"] else 0,"settled":l["settled"],"paired":l["paired"]} for l in report["leagues"]]},ensure_ascii=False))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",required=True);p.add_argument("--ledger",required=True);p.add_argument("--benchmark",required=True);a=p.parse_args();publish(a.site,a.ledger,a.benchmark)
