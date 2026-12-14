"""Assemble the mobile dashboard after all validated reports have been generated."""
import argparse, shutil
from pathlib import Path
from html.parser import HTMLParser

PAGES=("current-research.html","prospective-results.html","benchmark.html","shadow.html","team-explorer.html","event-archive.html","research-archive.html","data-health.html","legacy.html")
NAV=(("./","Hem"),("current-research.html","Matcher"),("team-explorer.html","Statistik"),("prospective-results.html","Resultat"))
STYLE='<style id="football-nav-style">.football-nav{position:fixed;z-index:999;bottom:0;left:0;right:0;background:#142332;border-top:1px solid #34495d;padding:6px 6px calc(6px + env(safe-area-inset-bottom));display:flex;justify-content:center;gap:2px}.football-nav a{flex:1;max-width:195px;display:flex;justify-content:center;align-items:center;min-height:44px;padding:6px 2px;color:#aec2d2;text-decoration:none;font:14px system-ui}.football-nav a[aria-current="page"]{color:#8edfc8;font-weight:700}.football-nav a:focus-visible{outline:2px solid #8edfc8}body{padding-bottom:calc(70px + env(safe-area-inset-bottom))!important}</style>'

class Links(HTMLParser):
    def __init__(self):super().__init__();self.hrefs=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            href=dict(attrs).get("href")
            if href:self.hrefs.append(href)

def navigation(page):
    return '<nav class="football-nav" aria-label="Huvudmeny">'+''.join('<a href="'+href+'"'+(' aria-current="page"' if href==page else '')+'>'+name+'</a>' for href,name in NAV)+'</nav>'

def decorate(body,page):
    if 'class="football-nav"' in body:return body
    markup=STYLE+navigation(page)
    if "</body>" in body:return body.replace("</body>",markup+"</body>",1)
    return body+markup

def assemble(site,template=None):
    site=Path(site);template=Path(template) if template else Path(__file__).with_name("mobile-home.html")
    required=[p for p in PAGES if p!="legacy.html"]+["index.html","manifest.webmanifest","sw.js","icon-192.png","icon-512.png","apple-touch-icon.png"]
    for name in required:
        p=site/name
        if not p.is_file() or p.is_symlink():raise ValueError("Missing or unsafe "+name)
    body=template.read_text(encoding="utf-8")
    links=Links();links.feed(body)
    if not set(PAGES).issubset(links.hrefs):raise ValueError("Dashboard links incomplete")
    legacy=site/"legacy.html"
    if legacy.exists():raise ValueError("Dashboard already assembled")
    shutil.copyfile(site/"index.html",legacy)
    for page in PAGES:
        p=site/page;p.write_text(decorate(p.read_text(encoding="utf-8"),page),encoding="utf-8")
    (site/"index.html").write_text(body,encoding="utf-8")
    # Keep only the offline shell cached. All reports and match data remain network-only.
    sw=(site/"sw.js").read_text(encoding="utf-8")
    if "football-ai-pwa-free-v1" not in sw:raise ValueError("Unexpected service worker")
    (site/"sw.js").write_text(sw.replace("football-ai-pwa-free-v1","football-ai-pwa-free-v19"),encoding="utf-8")
    print("Mobile dashboard assembled:",len(PAGES),"linked reports")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--site",required=True);a=p.parse_args();assemble(a.site)
