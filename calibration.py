"""Prospective calibration diagnostics; never refit or modify frozen forecasts."""
import argparse, html, json, math
from pathlib import Path
from datetime import datetime, timezone
from prospective import KEYS, NAMES, MODEL, ATTR, LICENSE, check_probs, moment, dump
from benchmark import outcomes
from mobile_home import decorate

LABELS=("Hemmavinst","Oavgjort","Bortavinst","Över 1,5 mål","Över 2,5 mål","Över 3,5 mål","Båda gör mål")
BINS=5
MIN_N=100

def wilson(success,n):
    if not n:return None
    z=1.959963984540054
    p=success/n;den=1+z*z/n
    center=(p+z*z/(2*n))/den
    margin=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return [max(0.,center-margin),min(1.,center+margin)]

def reliability(pairs):
    groups=[[] for _ in range(BINS)]
    for p,y in pairs:
        if type(p) not in (int,float) or not math.isfinite(p) or not 0<=p<=1 or type(y) is not int or y not in (0,1):
            raise ValueError("Invalid calibration observation")
        groups[min(BINS-1,int(p*BINS))].append((p,y))
    n=len(pairs);bins=[]
    for i,group in enumerate(groups):
        k=len(group);s=sum(y for _,y in group)
        avg=sum(p for p,_ in group)/k if k else None
        actual=s/k if k else None
        bins.append({"lower":i/BINS,"upper":(i+1)/BINS,"n":k,"events":s,"mean_probability":avg,"observed_frequency":actual,"wilson_95":wilson(s,k)})
    ece=sum(b["n"]*abs(b["mean_probability"]-b["observed_frequency"]) for b in bins if b["n"])/n if n else None
    bias=sum(y-p for p,y in pairs)/n if n else None
    return {"n":n,"ece":ece,"observed_minus_expected":bias,"bins":bins,"status":"descriptive" if n>=MIN_N else "collecting"}

def summarize(ledger):
    output=[]
    for slug,name in NAMES.items():
        subset=[]
        for e in ledger["entries"].values():
            if e["league"]!=slug or e["model"]!=MODEL or e["status"]!="settled":continue
            if not moment(e["forecast_utc"])<=moment(e["registered_utc"])<moment(e["kickoff_utc"])<moment(e["settled_utc"]) or not check_probs(e["probabilities"]):
                raise ValueError("Invalid frozen forecast")
            subset.append((e["probabilities"],outcomes(e["score"])))
        metrics=[{"key":k,"label":label,**reliability([(p[k],y[i]) for p,y in subset])} for i,(k,label) in enumerate(zip(KEYS,LABELS))]
        output.append({"league":name,"settled":len(subset),"metrics":metrics})
    return output

def publish(site,ledger_path,now=None):
    now=now or datetime.now(timezone.utc);site=Path(site)
    ledger=json.loads(Path(ledger_path).read_text(encoding="utf-8"))
    report={"version":"2.7","as_of_utc":now.isoformat(),"model":MODEL,"bins":BINS,"leagues":summarize(ledger),"attribution":ATTR,"license":LICENSE}
    dump(site/"calibration.json",report)
    fmt=lambda x:"–" if x is None else f"{100*x:.1f}".replace(".",",")+" %"
    esc=html.escape
    body='<!doctype html><html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Football AI – Kalibrering</title><style>body{background:#101b28;color:#f1f5f9;font:15px/1.5 system-ui;margin:0}main{max-width:760px;margin:auto;padding:20px}section{background:#1b2b3c;border:1px solid #34495d;border-radius:14px;padding:16px;margin:15px 0}a{color:#8edfc8}p{color:#aec2d2}details{border-top:1px solid #34495d;padding:12px 0}summary{cursor:pointer;min-height:44px}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:8px 5px;border-bottom:1px solid #34495d;white-space:nowrap}</style><main><a href="./">← Football AI</a><h1>Sannolikhetskalibrering</h1>'
    body+=f"<p>Uppdaterad {esc(now.isoformat())}. Endast frysta prognoser som registrerats före match och har verifierat slutresultat. Ingen efterhandsanpassning.</p>"
    for l in report["leagues"]:
        body+=f"<section><h2>{esc(l['league'])}</h2><p>{l['settled']} avgjorda prognoser.</p>"
        if not l["settled"]:
            body+="<p>Inga utvärderade prognoser ännu. Inga kalibreringsvärden kan beräknas.</p>"
        else:
            if l["settled"]<MIN_N:body+="<p>Litet underlag: endast beskrivande värden, inga slutsatser om modellkvalitet.</p>"
            for m in l["metrics"]:
                body+=f"<details><summary>{esc(m['label'])} · ECE {fmt(m['ece'])}</summary><p>Observerat minus förväntat: {fmt(m['observed_minus_expected'])}</p><div class='scroll'><table><tr><th>Intervall</th><th>N</th><th>Snittprognos</th><th>Utfall</th><th>Wilson 95 %*</th></tr>"
                for b in m["bins"]:
                    interval=f"{fmt(b['lower'])}–{fmt(b['upper'])}"
                    ci="–" if b["wilson_95"] is None else "–".join(fmt(v) for v in b["wilson_95"])
                    body+=f"<tr><td>{interval}</td><td>{b['n']}</td><td>{fmt(b['mean_probability'])}</td><td>{fmt(b['observed_frequency'])}</td><td>{ci}</td></tr>"
                body+="</table></div></details>"
        body+="</section>"
    body+='<section><h2>Metod och begränsningar</h2><p>Fem fasta sannolikhetsintervall (vänsterinkluderande, sista inkluderar 100 %). ECE är ett viktat medel av absoluta avvikelser mellan prognossannolikhet och observerad frekvens. 1X2 analyseras separat per utfall. *Wilsonintervall är illustrativa binomialintervall; matchberoenden kan göra dem för snäva. ECE påverkas av urval och intervallval. Ingen automatisk omkalibrering, inga odds eller lönsamhetsmått.</p><p><a href="calibration.json">Mätvärden (JSON)</a> · <a href="prospective-results.html">Resultatregister</a></p><p>Data: <a href="https://www.openligadb.de/en/license">OpenLigaDB</a> (<a href="https://opendatacommons.org/licenses/odbl/1-0/">ODbL 1.0</a>).</p></section></main></html>'
    (site/"calibration.html").write_text(decorate(body,""),encoding="utf-8")
    index=site/"index.html";s=index.read_text(encoding="utf-8")
    anchor='<h2>Matchanalys och utvärdering</h2>'
    if anchor not in s:raise ValueError("Missing calibration anchor")
    index.write_text(s.replace(anchor,anchor+'<p><a href="calibration.html">Sannolikhetskalibrering</a></p>',1),encoding="utf-8")
    print(json.dumps({"calibration":{"settled":sum(l["settled"] for l in report["leagues"]),"leagues":len(report["leagues"])}},ensure_ascii=False))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",required=True);p.add_argument("--ledger",required=True);a=p.parse_args();publish(a.site,a.ledger)
