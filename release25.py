"""Release 2.5 assembly: validate report consistency and publish a free operations overview."""
import argparse, html, json, math, shutil
from datetime import datetime, timezone, timedelta
from pathlib import Path
from league_registry import NAMES
from prospective import check_probs, moment
from mobile_home import decorate, Links

RELEASE="10.0"
FILES=("index.html","current-research.html","match-detail.html","data-health.html","prospective-results.html","benchmark.html","shadow.html","team-explorer.html","event-archive.html","research-archive.html","legacy.html","manifest.webmanifest","sw.js","icon-192.png","icon-512.png","apple-touch-icon.png")
def load(path):
    if not path.is_file() or path.is_symlink():raise ValueError("Missing or unsafe "+path.name)
    return json.loads(path.read_text(encoding="utf-8"))

def validate(current,details,performance,ledger,now):
    made=moment(current["created_utc"])
    if current["version"]!="1.3" or details["version"]!="2.0" or made>now or now-made>timedelta(hours=1) or moment(current["valid_until"])<=now:
        raise ValueError("Report version or freshness invalid")
    for k in ("created_utc","valid_until","london_day"):
        if current[k]!=details[k]:raise ValueError("Detail report mismatch: "+k)
    forecasts={};quality=[]
    seen=set()
    for l in current["leagues"]:
        slug=l["slug"]
        if slug not in NAMES or slug in seen:raise ValueError("Invalid league registry")
        seen.add(slug);n=0
        if l["status"]=="ok":
            if (l.get("quality") or {}).get("status")!="candidate":raise ValueError("Unvalidated forecasts")
            for m in l["fixtures"]:
                key=(slug,m["id"])
                if key in forecasts or not check_probs(m["probabilities"]):raise ValueError("Invalid or duplicate forecast")
                forecasts[key]=m;n+=1
        elif l["fixtures"]:raise ValueError("Blocked league has forecasts")
        quality.append({"league":NAMES[slug],"slug":slug,"status":l["status"],"forecasts":n,"last_result":(l.get("quality") or {}).get("latest"),"reason":l.get("reason"),"missing_past":(l.get("quality") or {}).get("missing_past")})
    if seen!=set(NAMES):raise ValueError("Incomplete league registry")
    found=set()
    for m in details["matches"]:
        key=(m["slug"],m["id"])
        if key in found or key not in forecasts:raise ValueError("Unexpected match detail")
        f=forecasts[key]
        if any(m[k]!=f[k] for k in ("home","away","kickoff_utc","probabilities")):raise ValueError("Inconsistent match detail")
        found.add(key)
    expected={key for key,m in forecasts.items() if moment(m["kickoff_utc"])>now}
    if not expected.issubset(found):raise ValueError("Missing active match detail")
    entries=ledger["entries"];registered=settled=pending=void=0
    for slug,name in NAMES.items():
        subset=[e for e in entries.values() if e["league"]==slug and e["model"]=="1.3"]
        counts={k:sum(e["status"]==k for e in subset) for k in ("pending","settled","void")}
        if sum(counts.values())!=len(subset):raise ValueError("Invalid ledger state")
        reports=[l for l in performance["leagues"] if l["league"]==name]
        if len(reports)!=1 or reports[0]["registered"]!=len(subset) or any(reports[0][k]!=v for k,v in counts.items()):raise ValueError("Performance totals disagree with ledger")
        registered+=len(subset);settled+=counts["settled"];pending+=counts["pending"];void+=counts["void"]
    if any(e["league"] not in NAMES for e in entries.values()):raise ValueError("Unexpected ledger league")
    return {"version":RELEASE,"generated_utc":now.isoformat(),"analysis_utc":made.isoformat(),"valid_until":current["valid_until"],"scheduled_runs_per_day":4,"planned_cost_sek":0,"forecast_count":len(expected),"registered":registered,"settled":settled,"pending":pending,"void":void,"leagues":quality,"checks":"passed","odds":"not_connected","deployment":"not_confirmed_by_build"}

def page(result):
    e=html.escape
    labels={"ok":"Godkänd","blocked":"Blockerad","no_eligible_fixtures":"Inga godkända matcher"}
    rows="".join(f"<tr><td>{e(x['league'])}</td><td>{e(labels.get(x['status'],x['status']))}</td><td>{x['forecasts']}</td><td>{e(str(x['last_result'] or '–'))}</td><td>{e(str(x.get('reason') or '–'))}</td></tr>" for x in result["leagues"])
    body=f'''<!doctype html><html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>Football AI – Driftstatus</title><style>body{{background:#101b28;color:#f1f5f9;font:15px/1.5 system-ui;margin:0}}main{{max-width:760px;margin:auto;padding:20px}}section{{background:#1b2b3c;border:1px solid #34495d;border-radius:14px;padding:16px;margin:15px 0}}a{{color:#8edfc8}}p{{color:#aec2d2}}.scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse;font-size:13px}}td,th{{text-align:left;padding:9px 5px;border-bottom:1px solid #34495d}}</style><main><a href="./">← Football AI</a><h1>Driftstatus · {RELEASE}</h1><p>Ögonblicksbild vid senaste byggkörningen, inte en liveövervakning. Publiceringskontroll: <a href="https://github.com/magnusolofsson1999-dotcom/MagnuZ/actions/workflows/football-free.yml">GitHub Actions</a>.</p><section><h2>Senaste byggkontroll</h2><p>{e(result['generated_utc'])}</p><p>Intern rapportkontroll godkänd. {result['forecast_count']} matchprognoser vid kontrollen. {result['registered']} registrerade, {result['settled']} avgjorda, {result['pending']} väntar, {result['void']} uteslutna.</p><p>Analys skapad: {e(result['analysis_utc'])}. Senast giltig till: {e(result['valid_until'])}, med ytterligare aktualitetskontroll i matchcentret.</p></section><section><h2>Ligastatus vid byggtillfället</h2><div class="scroll"><table><tr><th>Liga</th><th>Status</th><th>Prognoser</th><th>Senaste resultat</th><th>Kontrollbesked</th></tr>{rows}</table></div></section><section><h2>Drift och begränsningar</h2><p>Fyra schemalagda analyser per dygn (01:17, 07:17, 13:17 och 19:17 UTC). Planerad kostnad 0 kr med publikt repo och standardrunner. GitHub kan fördröja eller inaktivera schemat. Ingen extern betalserver, oddsanslutning eller verifierad lönsamhet. Favoriter lagras lokalt i webbläsaren.</p><p><a href="release-status.json">Byggstatus (JSON)</a> · <a href="data-health.html">Datakontroll</a></p></section></main></html>'''
    return decorate(body,"")

def assemble(site,now=None,templates=None):
    site=Path(site);templates=Path(templates) if templates else Path(__file__).parent
    now=now or datetime.now(timezone.utc)
    for name in FILES:
        if not (site/name).is_file() or (site/name).is_symlink():raise ValueError("Missing or unsafe "+name)
    result=validate(load(site/"current-research.json"),load(site/"match-detail.json"),load(site/"prospective-results.json"),load(site/"prospective-ledger.json"),now)
    for name in ("match-center.html","match-center.js"):
        if not (templates/name).is_file():raise ValueError("Missing "+name)
    (site/"match-center.html").write_text(decorate((templates/"match-center.html").read_text(encoding="utf-8"),"current-research.html"),encoding="utf-8")
    shutil.copyfile(templates/"match-center.js",site/"match-center.js")
    (site/"release-status.html").write_text(page(result),encoding="utf-8")
    (site/"release-status.json").write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    for name in (*FILES,"match-center.html","release-status.html"):
        if not name.endswith(".html"):continue
        p=site/name;s=p.read_text(encoding="utf-8")
        s=s.replace('href="current-research.html">Matcher</a>','href="match-center.html">Matcher</a>').replace('href="current-research.html" aria-current="page">Matcher</a>','href="match-center.html" aria-current="page">Matcher</a>')
        if name=="index.html":
            if "Free Edition · version 2.1" not in s:raise ValueError("Unexpected dashboard version")
            s=s.replace("Free Edition · version 2.1","Free Edition · version "+RELEASE,1)
            s=s.replace('<a href="current-research.html">Visa matchanalysen</a>','<a href="match-center.html">Öppna matchcenter och favoriter</a>',1)
            s=s.replace('<a class="tile" href="current-research.html">','<a class="tile" href="match-center.html">',1)
            s=s.replace('href="current-research.html"><svg','href="match-center.html"><svg',1)
            anchor='<h2 id="settings">Drift och datakällor</h2>'
            if anchor not in s:raise ValueError("Missing status link anchor")
            s=s.replace(anchor,anchor+'<p><a href="release-status.html">Senaste bygg- och driftstatus</a></p>',1)
        p.write_text(s,encoding="utf-8")
    links=Links();links.feed((site/"index.html").read_text(encoding="utf-8"))
    for name in ("match-center.html","release-status.html","match-detail.html"):
        if name not in links.hrefs:raise ValueError("Release link missing: "+name)
    sw=site/"sw.js";s=sw.read_text(encoding="utf-8")
    if "football-ai-pwa-free-v19" not in s:raise ValueError("Unexpected service worker")
    sw.write_text(s.replace("football-ai-pwa-free-v19","football-ai-pwa-free-v100"),encoding="utf-8")
    print(json.dumps({"release":result},ensure_ascii=False))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",required=True);a=p.parse_args();assemble(a.site)
