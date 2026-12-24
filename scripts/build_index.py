#!/usr/bin/env python3
"""Build the CouncilWatch site pages from the data files.

    python3 scripts/build_index.py          # write the pages
    python3 scripts/build_index.py --check  # exit 1 if any page is out of date

Inputs
  data/meetings.json   one row per meeting (watcher keeps it current)
  data/logs/*.json     meeting logs (scripts/import_logs.py)
  data/threads.json    one line per subject per meeting (import_logs.py)

Outputs
  index.html                 meeting timeline with filters and search
  m/<date>-<type>/index.html one page per logged meeting, every topic linked
  topics/index.html          every subject
  topics/<slug>/index.html   one subject across all meetings
  data/search.json           every topic row, for the search box

The findings pages under meetings/ (made by the admin app) are not touched.
A findings page that meetings.json doesn't mention still gets a row, with a
warning, so nothing published disappears.
"""
import html
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
AGENDA = "https://www.collegeparkga.gov/AgendaCenter"


# ---------- helpers ----------

def esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


def inline(md: str) -> str:
    """Markdown links and bold in log text to HTML. Text is escaped first."""
    s = esc(md)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
               lambda m: f'<a href="{m.group(2)}" target="_blank" rel="noopener">{m.group(1)}</a>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    return s


def plain(md: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", md or "")
    return re.sub(r"\*\*(.+?)\*\*", r"\1", s)


THUMBS = ROOT / "assets" / "thumbs"
# A file named <video_id>-pick.jpg (added by hand) beats the downloaded ones.
THUMB_ORDER = ("{vid}-pick.jpg", "{vid}-mid.jpg", "{vid}.jpg")


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def nice_date(iso: str, fmt="%b %-d, %Y") -> str:
    try:
        return date.fromisoformat(iso).strftime(fmt)
    except ValueError:
        return iso


STYLE = """
:root{--bg:#0a0a0f;--panel:#12121a;--line:rgba(255,255,255,.08);--text:#e0e0e0;--muted:#8a8a96;--red:#c41e3a;--chip:#1c1c27}
*{margin:0;padding:0;box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}
body{background:var(--bg);color:var(--text);font-family:Georgia,'Times New Roman',serif;line-height:1.55;-webkit-tap-highlight-color:transparent}
a{color:inherit}
a,button,input,select,label{touch-action:manipulation}
button,input,select{font-family:system-ui,-apple-system,sans-serif}
:focus-visible{outline:2px solid #ff5b52;outline-offset:2px;border-radius:4px}
.skip{position:absolute;left:-999px;top:0;background:var(--red);color:#fff;padding:.6rem 1rem;font-family:system-ui,sans-serif;z-index:20}
.skip:focus{left:max(8px,env(safe-area-inset-left))}
.wrap{max-width:1000px;margin:0 auto;padding:0 max(16px,env(safe-area-inset-right)) 0 max(16px,env(safe-area-inset-left))}
.header{text-align:center;padding:calc(2.5rem + env(safe-area-inset-top)) 1rem 1.5rem;border-bottom:1px solid var(--line)}
.logo{font-size:2.2rem;font-weight:700;letter-spacing:-.025em;line-height:1.1;text-decoration:none}
.logo span{color:var(--red)}
.tagline{color:var(--muted);font-size:.95rem;margin-top:.4rem;font-style:italic}
.nav{display:flex;gap:.4rem;justify-content:center;margin-top:.6rem;font-size:.9rem}
.nav a{color:var(--muted);text-decoration:none;display:inline-flex;align-items:center;min-height:44px;padding:0 .6rem;border-radius:8px}
.nav a[aria-current]{color:var(--text)}
.footer{text-align:center;padding:2rem 2rem calc(2rem + env(safe-area-inset-bottom));color:#777;font-size:.8rem;margin-top:3rem;border-top:1px solid var(--line)}
.chip{display:inline-block;font-family:system-ui,sans-serif;font-size:.7rem;font-weight:600;letter-spacing:.06em;text-transform:uppercase;padding:.15rem .5rem;border-radius:999px;background:var(--chip);color:var(--muted);white-space:nowrap;text-decoration:none}
a.chip{transition:transform 100ms ease-out,background-color 100ms ease-out}
a.chip:active{transform:scale(.96);background:#2a2a38;color:var(--text)}
@media (pointer:coarse){a.chip{display:inline-flex;align-items:center;min-height:44px;padding:0 .9rem;font-size:.75rem}.tags,.card .tags{gap:.5rem}}
@media (hover:hover){.nav a:hover{color:var(--text)}a.chip:hover{color:var(--text)}}
.tnum,.t,.dnum,.line .d{font-variant-numeric:tabular-nums}
.totop{position:fixed;right:max(16px,env(safe-area-inset-right));bottom:calc(16px + env(safe-area-inset-bottom));z-index:6;display:inline-flex;align-items:center;justify-content:center;min-width:44px;min-height:44px;padding:0 .9rem;border-radius:999px;background:rgba(28,28,39,.8);-webkit-backdrop-filter:saturate(180%) blur(16px);backdrop-filter:saturate(180%) blur(16px);border:1px solid rgba(255,255,255,.12);color:var(--text);font-family:system-ui,sans-serif;font-size:.85rem;text-decoration:none;opacity:0;pointer-events:none;transition:opacity 160ms ease-out,transform 100ms ease-out}
.totop.on{opacity:1;pointer-events:auto}
.totop:active{transform:scale(.96)}
@keyframes cw-in{from{opacity:0;transform:translateY(-4px) scale(.98)}to{opacity:1;transform:none}}
@keyframes cw-fade{from{opacity:0}to{opacity:1}}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}*,*::before,*::after{transition-duration:.01ms!important;animation-name:cw-fade!important}a.chip:active,.totop:active{transform:none}}
@media (prefers-reduced-transparency:reduce){.totop{background:#1c1c27;-webkit-backdrop-filter:none;backdrop-filter:none}}
@media (prefers-contrast:more){:root{--muted:#c0c0cc;--line:rgba(255,255,255,.35)}.chip{border:1px solid rgba(255,255,255,.5)}.totop{background:#1c1c27;border-color:#aaa;-webkit-backdrop-filter:none;backdrop-filter:none}}
.chip.type{color:#fff;background:#2a2a38}
.chip.workshop{background:#24415f}.chip.special{background:#5a3b16}.chip.combined{background:#2f3d57}.chip.budget{background:#3d2f57}.chip.bida{background:#2f4a3a}.chip.retreat{background:#4a3a2f}
.chip.s-log{background:var(--red);color:#fff}.chip.s-page{background:#3a1d24;color:#f2b8c2}.chip.s-video{background:#22222e}.chip.s-none{background:transparent;border:1px solid var(--line)}
.sans{font-family:system-ui,-apple-system,sans-serif}
h1{font-size:1.9rem;line-height:1.15;letter-spacing:-.02em;margin:2rem 0 .5rem}
h2{font-size:1.25rem;line-height:1.25;letter-spacing:-.01em;margin:2rem 0 .8rem;padding-bottom:.4rem;border-bottom:1px solid var(--line)}
.muted{color:var(--muted)}
.small{font-size:.85rem}
"""


SHELL_JS = """
(function(){
  var b=document.querySelector('.totop');if(!b)return;
  var on=false;
  function f(){var s=window.scrollY>window.innerHeight*1.5;if(s!==on){on=s;b.classList.toggle('on',s);}}
  window.addEventListener('scroll',f,{passive:true});f();
})();
"""


def shell(title: str, body: str, desc: str = "", extra_head: str = "", nav: str = "") -> str:
    def nav_link(href, label, key):
        cur = ' aria-current="page"' if key == nav else ""
        return f'<a href="{href}"{cur}>{label}</a>'
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="color-scheme" content="dark">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<style>{STYLE}{extra_head}</style>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<div class="header" id="top">
  <a class="logo" href="/">Council<span>Watch</span></a>
  <div class="tagline">Watching the meetings so you don't have to, College Park, GA</div>
  <nav class="nav sans" aria-label="Site">{nav_link("/", "Meetings", "meetings")}{nav_link("/topics/", "Topics", "topics")}{nav_link("/countdown/", "The Countdown", "")}</nav>
</div>
<main id="main">
{body}
</main>
<a class="totop" href="#top" aria-label="Back to top">&uarr; Top</a>
<div class="footer">CouncilWatch.app, civic accountability through transparency</div>
<script>{SHELL_JS}</script>
<script src="/assets/notice.js" defer></script></body>
</html>
"""


# ---------- load ----------

def load():
    meetings = json.loads((DATA / "meetings.json").read_text())
    types = meetings["types"]
    rows = meetings["meetings"]
    logs = {}
    for p in sorted((DATA / "logs").glob("*.json")):
        d = json.loads(p.read_text())
        logs[d["slug"]] = d
    threads = json.loads((DATA / "threads.json").read_text()) if (DATA / "threads.json").exists() else []
    warnings = []

    known = set()
    for r in rows:
        if r.get("page"):
            known.add(r["page"])
        known.update(r.get("duplicates", []))
    for folder in sorted((ROOT / "meetings").glob("*/*/")):
        if not (folder / "index.html").exists():
            continue
        rel = folder.relative_to(ROOT).as_posix() + "/"
        if rel not in known:
            # A newly published findings page for a video already on the list:
            # attach it to that meeting instead of adding a second card.
            match = next((r for r in rows if r.get("video_id") == folder.name and not r.get("page")), None)
            if match:
                match["page"] = rel
                known.add(rel)
                continue
            warnings.append(f"{rel} is not in data/meetings.json; listed by its folder date. Add a row to set the real date and type.")
            rows.append({"date": folder.parent.name, "type": "regular", "video_id": folder.name, "page": rel,
                         "title": f"Council meeting ({folder.name})"})
    for r in rows:
        for p in [r.get("page")] + r.get("duplicates", []):
            if p and not (ROOT / p / "index.html").exists():
                warnings.append(f"{p} is listed in data/meetings.json but has no index.html.")

    for r in rows:
        r["slug"] = f'{r["date"]}-{r["type"]}'
        r["log"] = logs.get(r["slug"])
    for r in rows:
        t = r.get("transcript_text")
        if t is None:
            continue
        if not (isinstance(t, dict) and t.get("path") == f'data/transcripts/{r["slug"]}.txt' and (ROOT / t["path"]).is_file()):
            warnings.append(f'{r["slug"]}: transcript_text has no file at data/transcripts/{r["slug"]}.txt, so it is not shown.')
            r.pop("transcript_text")
    for slug in logs:
        if not any(r["slug"] == slug for r in rows):
            warnings.append(f"log {slug} has no matching row in data/meetings.json")
    return types, rows, logs, threads, warnings


def status(r):
    if r.get("log"):
        return "s-log", "Full log"
    if r.get("page"):
        return "s-page", "Findings page"
    if r.get("video_id"):
        return "s-video", "Video only"
    return "s-none", "Not covered yet"


def meeting_href(r):
    # The newspaper-style report comes first; the topic log is a second link.
    if r.get("page"):
        return f'/{r["page"]}'
    if r.get("log"):
        return f'/m/{r["slug"]}/'
    if r.get("video_id"):
        return f'https://www.youtube.com/watch?v={r["video_id"]}'
    links = r.get("links", {})
    return links.get("packet") or links.get("agenda") or AGENDA


# ---------- home ----------

HOME_CSS = """
.featured{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:1rem;margin:1.5rem 0}
.feat{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:1rem 1.2rem;text-decoration:none;transition:transform 100ms ease-out,background-color 100ms ease-out}
.feat:active{transform:scale(.985);background:#181822}
.feat h3{color:#ff5b52;font-size:1.1rem;letter-spacing:-.01em}
.tools-edge{height:1px}
.tools{position:sticky;top:0;z-index:5;margin:0 -16px;padding:calc(.7rem + env(safe-area-inset-top)) 16px .7rem;background:rgba(10,10,15,.72);-webkit-backdrop-filter:saturate(180%) blur(20px);backdrop-filter:saturate(180%) blur(20px);display:flex;flex-wrap:wrap;gap:.5rem;align-items:center}
@supports not ((backdrop-filter:blur(1px)) or (-webkit-backdrop-filter:blur(1px))){.tools{background:rgba(10,10,15,.97)}}
.tools::after{content:"";position:absolute;left:0;right:0;top:100%;height:14px;background:linear-gradient(rgba(10,10,15,.55),rgba(10,10,15,0));pointer-events:none;opacity:0;transition:opacity 160ms ease-out}
.tools.stuck::after{opacity:1}
.tools input,.tools select,.fbtn,.fclear{font-size:1rem;background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:10px;padding:0 .75rem;min-height:44px}
.tools input{flex:1 1 220px;min-width:0}
.tools select{flex:0 1 auto;max-width:100%}
.fbtn,.fclear{cursor:pointer;font-weight:600;transition:transform 100ms ease-out,background-color 100ms ease-out}
.fbtn:active,.fclear:active{transform:scale(.97);background:#1c1c27}
.fbtn{display:none}
.fbtn[aria-expanded="true"]{background:#22222e;border-color:rgba(255,255,255,.2)}
.fclear{background:transparent;color:var(--muted)}
.fpanel{display:contents}
.counts{font-size:.8rem;color:var(--muted);width:100%}
#results{margin:1rem 0}
#results .msg{padding:1rem 0;color:var(--muted);font-family:system-ui,sans-serif;font-size:.9rem}
#results .hit{padding:.6rem 0;border-bottom:1px solid var(--line)}
#results .hit a.t{color:var(--red);font-weight:700;font-family:system-ui,sans-serif;font-size:.85rem;text-decoration:none;margin-right:.4rem;display:inline-flex;align-items:center;min-height:44px}
#results .hit a{text-decoration:none}
#results .hit a:active{opacity:.65}
@media (max-width:640px){
  .fbtn{display:inline-flex;align-items:center;gap:.4rem;flex:0 0 auto}
  .tools input{flex:1 1 0}
  .fpanel{display:none;width:100%;flex-wrap:wrap;gap:.5rem;transform-origin:top right}
  .fpanel.open{display:flex;animation:cw-in 160ms ease-out}
  .fpanel select{flex:1 1 calc(50% - .25rem);min-width:0}
  .fpanel .fclear{flex:1 1 100%}
}
@media (prefers-reduced-transparency:reduce){.tools{background:rgba(10,10,15,.98);-webkit-backdrop-filter:none;backdrop-filter:none}}
@media (prefers-contrast:more){.tools{background:var(--bg);-webkit-backdrop-filter:none;backdrop-filter:none;border-bottom:1px solid #aaa}.tools::after{display:none}}
.month{margin-top:2rem}
.month>h2{font-size:.85rem;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-family:system-ui,sans-serif;border:0;margin-bottom:.9rem}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,290px),1fr));gap:1rem}
.card{position:relative;display:flex;flex-direction:column;background:var(--panel);border:1px solid var(--line);border-radius:14px;overflow:hidden;transition:transform 120ms ease-out,border-color 120ms ease-out}
.card:active{transform:scale(.985)}
.card .pic{position:relative;aspect-ratio:16/9;background:#16161f;overflow:hidden}
.card .pic img{display:block;width:100%;height:100%;object-fit:cover;transition:transform 200ms ease-out}
.card .pic::after{content:"";position:absolute;inset:auto 0 0 0;height:45%;background:linear-gradient(rgba(10,10,15,0),rgba(10,10,15,.55));pointer-events:none}
.card .ph{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:.2rem;font-family:system-ui,sans-serif;color:rgba(255,255,255,.85);background:linear-gradient(135deg,#2a2a38,#14141c)}
.card .ph b{font-size:2.4rem;line-height:1;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.card .ph span{font-size:.75rem;letter-spacing:.08em;text-transform:uppercase;color:rgba(255,255,255,.6)}
.card .ph.workshop{background:linear-gradient(135deg,#24415f,#14141c)}.card .ph.special{background:linear-gradient(135deg,#5a3b16,#14141c)}
.card .ph.combined{background:linear-gradient(135deg,#2f3d57,#14141c)}.card .ph.budget{background:linear-gradient(135deg,#3d2f57,#14141c)}
.card .ph.bida{background:linear-gradient(135deg,#2f4a3a,#14141c)}.card .ph.retreat{background:linear-gradient(135deg,#4a3a2f,#14141c)}
.card .when{position:absolute;left:.6rem;top:.6rem;z-index:1;font-family:system-ui,sans-serif;font-size:.8rem;font-weight:600;padding:.25rem .55rem;border-radius:8px;background:rgba(10,10,15,.72);-webkit-backdrop-filter:blur(12px);backdrop-filter:blur(12px);font-variant-numeric:tabular-nums}
.card .cov{position:absolute;right:.6rem;bottom:.6rem;z-index:1}
.card .play{position:absolute;left:.6rem;bottom:.6rem;z-index:1;font-family:system-ui,sans-serif;font-size:.75rem;color:rgba(255,255,255,.9)}
.card .bd{display:flex;flex-direction:column;gap:.5rem;padding:.85rem 1rem 1rem;flex:1}
.card .top{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center}
.card h3{font-size:1.1rem;line-height:1.25;letter-spacing:-.01em;font-weight:700}
.card h3 a{text-decoration:none}
.card h3 a::after{content:"";position:absolute;inset:0;z-index:1}
.card h3 a:focus-visible{outline:none}
.card:has(h3 a:focus-visible){outline:2px solid #ff5b52;outline-offset:2px}
.card ul{list-style:none;display:flex;flex-direction:column;gap:.35rem;color:#c8c8d0;font-size:.9rem;line-height:1.4}
.card li{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;padding-left:.8rem;position:relative}
.card li::before{content:"";position:absolute;left:0;top:.55em;width:4px;height:4px;border-radius:50%;background:var(--red)}
.card .tags{position:relative;z-index:2;display:flex;flex-wrap:wrap;gap:.3rem;margin-top:auto;padding-top:.2rem}
.card .none{font-size:.85rem;color:var(--muted);font-family:system-ui,sans-serif}
.card .dek{font-size:.95rem;line-height:1.45;color:#c8c8d0;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.card .inside{display:flex;flex-direction:column;gap:.3rem;font-size:.88rem;line-height:1.35;border-top:1px solid var(--line);padding-top:.55rem}
.card .inside b{font-family:system-ui,sans-serif;font-size:.7rem;letter-spacing:.08em;text-transform:uppercase;color:var(--red)}
.card .inside span{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;color:#d8d8e0}
.card .cityfiles{position:relative;z-index:2;display:flex;flex-wrap:wrap;align-items:center;gap:.1rem .9rem;font-family:system-ui,sans-serif;font-size:.8rem;border-top:1px solid var(--line);padding-top:.35rem}
.card .cityfiles b{font-size:.7rem;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:600}
.card .cityfiles a{display:inline-flex;align-items:center;min-height:44px;color:#c8c8d0;text-underline-offset:3px}
.card .cityfiles span{color:var(--muted)}
.card .foot{position:relative;z-index:2;display:flex;flex-wrap:wrap;gap:.2rem 1rem;margin-top:auto;padding-top:.3rem;font-family:system-ui,sans-serif;font-size:.85rem}
.card .foot a{display:inline-flex;align-items:center;min-height:44px;text-decoration:none;font-weight:600;color:#ff5b52}
.card .foot a.alt{color:var(--muted);font-weight:500}
.card .foot a:active{opacity:.65}
@media (hover:hover){.card:hover{border-color:rgba(255,255,255,.2)}.card:hover .pic img{transform:scale(1.03)}.card h3 a:hover{text-decoration:underline}}
@media (prefers-reduced-transparency:reduce){.card .when{background:#0a0a0f;-webkit-backdrop-filter:none;backdrop-filter:none}}
@media (prefers-contrast:more){.card{border-color:#888}.card .pic::after{display:none}}
@media (prefers-reduced-motion:reduce){.card:active{transform:none}.card:hover .pic img{transform:none}}
"""

HOME_JS = """
(function(){
  var q=document.getElementById('q'),fy=document.getElementById('fy'),ft=document.getElementById('ft'),
      fg=document.getElementById('fg'),fs=document.getElementById('fs'),res=document.getElementById('results'),
      counts=document.getElementById('counts'),fbtn=document.getElementById('fbtn'),fpanel=document.getElementById('fpanel'),
      fclear=document.getElementById('fclear'),tools=document.querySelector('.tools'),idx=null,loading=null;
  var mtgs=[].slice.call(document.querySelectorAll('.mtg'));
  var sel={y:fy,t:ft,g:fg,c:fs};
  function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function saveUrl(){
    try{
      var p=new URLSearchParams();
      if(q.value.trim())p.set('q',q.value.trim());
      Object.keys(sel).forEach(function(k){if(sel[k].value)p.set(k,sel[k].value);});
      var s=p.toString();
      history.replaceState(null,'',location.pathname+(s?'?'+s:'')+location.hash);
    }catch(e){}
  }
  function filter(){
    var n=0,active=0;
    Object.keys(sel).forEach(function(k){if(sel[k].value)active++;});
    mtgs.forEach(function(m){
      var t=m.dataset.type;
      var ok=(!fy.value||m.dataset.year===fy.value)
        &&(!ft.value||t===ft.value||(t==='combined'&&(ft.value==='workshop'||ft.value==='regular')))
        &&(!fs.value||m.dataset.status===fs.value)
        &&(!fg.value||m.dataset.tags.split('|').indexOf(fg.value)>-1);
      m.classList.toggle('hidden',!ok); if(ok)n++;
    });
    document.querySelectorAll('.month').forEach(function(s){s.classList.toggle('hidden',!s.querySelector('.mtg:not(.hidden)'));});
    counts.textContent=active?(n+(n===1?' meeting matches':' meetings match')+' your filters'):counts.dataset.all;
    fbtn.textContent=active?'Filters ('+active+')':'Filters';
    fclear.classList.toggle('hidden',!active);
  }
  function load(){
    if(idx)return Promise.resolve(idx);
    if(!loading)loading=fetch('/data/search.json').then(function(r){if(!r.ok)throw new Error(r.status);return r.json();})
      .then(function(j){idx=j;return j;},function(e){loading=null;throw e;});
    return loading;
  }
  function show(h){res.innerHTML=h;res.classList.remove('hidden');}
  function search(){
    var t=q.value.trim().toLowerCase();
    saveUrl();
    if(t.length<3){res.classList.add('hidden');res.innerHTML='';return;}
    if(!idx)show('<div class="msg">Loading every topic...</div>');
    load().then(function(){
      if(q.value.trim().toLowerCase()!==t)return;
      var words=t.split(/\\s+/);
      var hits=idx.filter(function(r){return words.every(function(w){return r.s.indexOf(w)>-1;});}).slice(0,60);
      if(!hits.length){show('<div class="msg">No moments match \\u201c'+esc(q.value.trim())+'\\u201d. Try fewer words or another spelling.</div>');return;}
      show('<h2>'+hits.length+(hits.length===60?'+':'')+(hits.length===1?' moment matches':' moments match')+'</h2>'+hits.map(function(r){
        return '<div class="hit"><a class="t" href="'+esc(r.url)+'" target="_blank" rel="noopener">'+esc(r.time)+'</a>'+
          '<a href="/m/'+esc(r.m)+'/">'+esc(r.d)+', '+esc(r.k)+'</a><div><strong>'+esc(r.topic)+'</strong>: '+esc(r.what)+'</div></div>';
      }).join(''));
    },function(){show('<div class="msg">Search could not load. Check your connection and try again.</div>');});
  }
  Object.keys(sel).forEach(function(k){sel[k].addEventListener('change',function(){filter();saveUrl();});});
  var tm;q.addEventListener('input',function(){clearTimeout(tm);tm=setTimeout(search,150);});
  q.addEventListener('focus',function(){load().catch(function(){});},{once:true});
  fbtn.addEventListener('click',function(){
    var open=fbtn.getAttribute('aria-expanded')!=='true';
    fbtn.setAttribute('aria-expanded',open);fpanel.classList.toggle('open',open);
    if(open)fy.focus();
  });
  fclear.addEventListener('click',function(){Object.keys(sel).forEach(function(k){sel[k].value='';});filter();saveUrl();q.focus();});
  document.addEventListener('keydown',function(e){if(e.key==='Escape'&&fpanel.classList.contains('open')){fbtn.click();fbtn.focus();}});
  if('IntersectionObserver' in window){
    new IntersectionObserver(function(e){tools.classList.toggle('stuck',!e[0].isIntersecting);}).observe(document.querySelector('.tools-edge'));
  }
  try{
    var p=new URLSearchParams(location.search);
    Object.keys(sel).forEach(function(k){var v=p.get(k);if(v&&[].some.call(sel[k].options,function(o){return o.value===v;}))sel[k].value=v;});
    if(p.get('q')){q.value=p.get('q');}
  }catch(e){}
  filter();
  if(q.value)search();
})();
"""


def thumb(r):
    """Site path of the meeting's picture, or None. A hand-picked frame wins."""
    vid = r.get("video_id")
    if not vid:
        return None
    for name in THUMB_ORDER:
        f = THUMBS / name.format(vid=vid)
        if f.exists():
            return "/" + f.relative_to(ROOT).as_posix()
    return None


def report_summary(page):
    """Headline, teaser, finding count and next stories from a findings page."""
    f = ROOT / page / "index.html"
    if not page or not f.exists():
        return None
    h = f.read_text(errors="replace")

    def grab(cls, n=1):
        out = re.findall(r'class="%s"[^>]*>(.*?)</' % cls, h, re.S)
        return [html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in out[:n]]
    # Older reports (before 2026) use lead-title, lead-excerpt and h4 story titles.
    stories = grab("card-title", 4) or [
        html.unescape(re.sub(r"<[^>]+>", "", x)).strip()
        for x in re.findall(r'class="med-card".*?<h4>(.*?)</h4>', h, re.S)[:4]]
    head = grab("lead-headline") or grab("lead-title") or stories[:1]
    if not head or not head[0]:
        return None
    teaser = grab("lead-teaser") or grab("lead-excerpt") or grab("med-excerpt")
    count = grab("meeting-count")
    if not count:
        n = len(set(re.findall(r"openCard\('([^']+)'\)", h)))
        count = [f"{n} findings"] if n else []
    more = [t for t in stories if t and t != head[0]][:2]
    return {"headline": head[0], "teaser": teaser[0] if teaser else "",
            "count": count[0] if count else "", "more": more}


def meeting_card(r, types) -> str:
    cls, label = status(r)
    lg = r.get("log")
    d = r["date"]
    tname = types.get(r["type"], r["type"])
    title = "BIDA meeting" if r["type"] == "bida" else tname
    href = meeting_href(r)
    ext = "" if href.startswith("/") else ' target="_blank" rel="noopener"'
    pic = thumb(r)
    if pic:
        img = (f'<img src="{esc(pic)}" alt="" loading="lazy" decoding="async" width="640" height="360">'
               + ('<span class="play">&#9654; Video</span>' if "youtube.com" in href else ""))
    else:
        note = "Video coming" if r.get("city") and not r.get("video_id") else "No picture yet"
        img = (f'<div class="ph {esc(r["type"])}"><b>{nice_date(d, "%-d")}</b>'
               f'<span>{nice_date(d, "%b")} &middot; {note}</span></div>')
    body = ""
    rep_ = report_summary(r.get("page")) if r.get("page") else None
    headline = f'{title}, {nice_date(d, "%B %-d")}'
    if rep_:
        headline = rep_["headline"]
        if rep_["teaser"]:
            body += f'<p class="dek">{esc(rep_["teaser"])}</p>'
        if rep_["more"]:
            body += ('<div class="inside"><b>Also inside</b>'
                     + "".join(f"<span>{esc(t)}</span>" for t in rep_["more"]) + "</div>")
        foot = f'<a class="more" href="{esc(href)}">Read the report{(" &middot; " + esc(rep_["count"])) if rep_["count"] else ""}</a>'
        if lg:
            foot += f'<a class="more alt" href="/m/{esc(r["slug"])}/">Every topic</a>'
        body += f'<div class="foot">{foot}</div>'
    elif lg:
        hl = [plain(g) for g in lg["glance"][:2]]
        body += "<ul>" + "".join(f"<li>{esc(h)}</li>" for h in hl) + "</ul>"
        body += '<div class="tags">' + "".join(
            f'<a class="chip" href="/topics/{slugify(t)}/">{esc(t)}</a>' for t in lg["tags"][:3]) + "</div>"
    elif r.get("page"):
        body += '<div class="none">Findings page, no full topic log yet.</div>'
    elif r.get("video_id"):
        body += '<div class="none">Video only. Not logged yet.</div>'
    else:
        body += '<div class="none">Agenda posted by the city. Not covered yet.</div>'
    files = "".join(f'<a href="{esc(u)}" target="_blank" rel="noopener">{esc(lbl)}</a>' for lbl, u in city_docs(r))
    n_ord = len(r.get("ordinances", []))
    if n_ord:
        files += f'<span>{n_ord} ordinance{"s" if n_ord > 1 else ""}</span>'
    if files:
        body += f'<div class="cityfiles"><b>City files</b>{files}</div>'
    if r.get("transcript_text") and not has_timed_transcript(r):
        body += (f'<div class="cityfiles"><b>Transcript</b><a href="/m/{esc(r["slug"])}/transcript/">Read the text</a>'
                 '<span>no time marks</span></div>')
    return (f'<article class="mtg card" data-type="{esc(r["type"])}" data-year="{d[:4]}" data-status="{cls}" '
            f'data-tags="{esc("|".join(lg["tags"]) if lg else "")}">'
            f'<div class="pic">{img}<span class="when">{nice_date(d, "%a, %b %-d")}</span>'
            f'<span class="chip {cls} cov">{label}</span></div>'
            f'<div class="bd"><div class="top"><span class="chip type {esc(r["type"])}">{esc(tname)}</span></div>'
            f'<h3><a href="{esc(href)}"{ext}>{esc(headline)}</a></h3>{body}</div></article>')


def home(types, rows, logs) -> str:
    order = {"workshop": 0, "combined": 1, "regular": 2}
    rows = sorted(rows, key=lambda r: (r["date"], -order.get(r["type"], 3)), reverse=True)
    today = date.today().isoformat()
    shown = [r for r in rows if r["date"] <= today and not r.get("cancelled")
             and (r.get("city") or r.get("page") or r.get("video_id"))]
    years = sorted({r["date"][:4] for r in shown}, reverse=True)
    all_tags = sorted({t for lg in logs.values() for t in lg["tags"]})

    by_month = {}
    for r in shown:
        by_month.setdefault(r["date"][:7], []).append(r)

    parts = []
    for month, ms in by_month.items():
        cards = [meeting_card(r, types) for r in ms]
        parts.append(f'<section class="month"><h2>{nice_date(month + "-01", "%B %Y")}</h2>'
                     f'<div class="cards">{"".join(cards)}</div></section>')

    n_log = sum(1 for r in shown if r.get("log"))
    n_missing = sum(1 for r in shown if status(r)[0] == "s-none")
    type_opts = "".join(f'<option value="{k}">{esc(v)}</option>' for k, v in types.items())
    year_opts = "".join(f'<option value="{y}">{y}</option>' for y in years)
    tag_opts = "".join(f'<option value="{esc(t)}">{esc(t)}</option>' for t in all_tags)
    all_counts = f"{len(shown)} meetings, {n_log} with a full log, {n_missing} not covered yet"

    body = f"""<div class="wrap">
<div class="featured">
  <a class="feat" href="/countdown/"><h3>The Countdown</h3><div class="muted">College Park Election Day, 2027</div></a>
</div>
<div class="tools-edge" aria-hidden="true"></div>
<div class="tools sans" role="search">
  <input id="q" type="search" placeholder="Search every topic: Six West, Denmark..." aria-label="Search every topic" enterkeyhint="search" autocomplete="off">
  <button type="button" class="fbtn" id="fbtn" aria-expanded="false" aria-controls="fpanel">Filters</button>
  <div class="fpanel" id="fpanel">
  <select id="fy" aria-label="Year"><option value="">All years</option>{year_opts}</select>
  <select id="ft" aria-label="Meeting type"><option value="">All meetings</option>{type_opts}</select>
  <select id="fg" aria-label="Topic"><option value="">All topics</option>{tag_opts}</select>
  <select id="fs" aria-label="Coverage"><option value="">Any coverage</option><option value="s-log">Full log</option><option value="s-page">Findings page</option><option value="s-video">Video only</option><option value="s-none">Not covered yet</option></select>
  <button type="button" class="fclear hidden" id="fclear">Clear filters</button>
  </div>
  <div class="counts" id="counts" aria-live="polite" data-all="{all_counts}">{all_counts}</div>
</div>
<div id="results" class="hidden" aria-live="polite"></div>
<div id="timeline">{"".join(parts)}</div>
<!-- The admin app adds a card after the next line when it publishes a meeting. This page is
     rebuilt from data/meetings.json right after, so the card below is never shown. -->
<div class="grid" hidden></div>
</div>
<script>{HOME_JS}</script>"""
    return shell("Council Watch: College Park, GA", body,
                 "Every College Park, GA council meeting, workshop and special meeting, with what happened and where to find it.",
                 extra_head=HOME_CSS, nav="meetings")


# ---------- meeting pages ----------

MEET_CSS = """
.docs{display:flex;flex-wrap:wrap;gap:.5rem;margin:1rem 0}
.docs a{font-family:system-ui,sans-serif;font-size:.85rem;text-decoration:none;border:1px solid var(--line);background:var(--panel);border-radius:10px;padding:0 .8rem;min-height:44px;display:inline-flex;align-items:center;transition:transform 100ms ease-out,background-color 100ms ease-out}
.docs a:active{transform:scale(.97);background:#1c1c27}
@media (hover:hover){.docs a:hover{border-color:#444}}
.hero{position:relative;display:block;margin:1rem 0;border-radius:14px;overflow:hidden;aspect-ratio:16/9;max-height:360px;width:100%;background:#16161f;transition:transform 120ms ease-out}
.hero:active{transform:scale(.99)}
.hero img{display:block;width:100%;height:100%;object-fit:cover}
.hero::after{content:"";position:absolute;inset:0;background:linear-gradient(rgba(10,10,15,0) 55%,rgba(10,10,15,.7))}
.hero span{position:absolute;left:1rem;bottom:.9rem;z-index:1;font-family:system-ui,sans-serif;font-weight:600;font-size:.95rem}
.secnav{position:sticky;top:0;z-index:5;margin:1rem -16px 0;padding:env(safe-area-inset-top) 16px 0;background:rgba(10,10,15,.72);-webkit-backdrop-filter:saturate(180%) blur(20px);backdrop-filter:saturate(180%) blur(20px)}
@supports not ((backdrop-filter:blur(1px)) or (-webkit-backdrop-filter:blur(1px))){.secnav{background:rgba(10,10,15,.97)}}
.secnav::after{content:"";position:absolute;left:0;right:0;top:100%;height:14px;background:linear-gradient(rgba(10,10,15,.55),rgba(10,10,15,0));pointer-events:none}
.secnav ul{display:flex;gap:.25rem;list-style:none;overflow-x:auto;scrollbar-width:none;-webkit-overflow-scrolling:touch;font-family:system-ui,sans-serif;font-size:.85rem}
.secnav ul::-webkit-scrollbar{display:none}
.secnav a{display:inline-flex;align-items:center;min-height:44px;padding:0 .75rem;white-space:nowrap;text-decoration:none;color:var(--muted);border-bottom:2px solid transparent;transition:color 100ms ease-out,border-color 100ms ease-out}
.secnav a:active{color:var(--text)}
.secnav a[aria-current="true"]{color:var(--text);border-bottom-color:var(--red)}
h2[id]{scroll-margin-top:calc(3.5rem + env(safe-area-inset-top))}
@media (prefers-reduced-transparency:reduce){.secnav{background:rgba(10,10,15,.98);-webkit-backdrop-filter:none;backdrop-filter:none}}
@media (prefers-contrast:more){.secnav{background:var(--bg);-webkit-backdrop-filter:none;backdrop-filter:none;border-bottom:1px solid #aaa}.secnav::after{display:none}}
.caveat{background:#17141b;border-left:3px solid var(--red);padding:.7rem 1rem;font-size:.85rem;color:#bbb;margin:1rem 0}
.jump{columns:2 300px;column-gap:2rem;font-size:.9rem;list-style:none}
.jump li{break-inside:avoid;display:flex;align-items:baseline;gap:.3rem}
.jump a{display:inline-flex;align-items:center;min-height:36px;padding:.2rem 0;transition:opacity 100ms ease-out}
.jump a:active{opacity:.65}
.jump a.t{font-family:system-ui,sans-serif;color:var(--red);font-weight:700;font-size:.8rem;text-decoration:none;min-width:4.2rem;flex:0 0 auto}
.jump a.i{text-decoration:none;color:#ccc;line-height:1.35}
@media (hover:hover){.jump a.i:hover{color:#fff;text-decoration:underline}}
@media (pointer:coarse){.jump a{min-height:44px}}
.glance li,.plain li{margin:.4rem 0 .4rem 1.1rem}
.row{border-top:1px solid var(--line);padding:.9rem 0;scroll-margin-top:calc(3.5rem + env(safe-area-inset-top))}
.row:target{background:#16161f}
.row .rt{display:flex;gap:.6rem;align-items:baseline;flex-wrap:wrap}
.row .rt a.t{font-family:system-ui,sans-serif;color:var(--red);font-weight:700;font-size:.85rem;text-decoration:none;display:inline-flex;align-items:center;min-height:44px}
.row .rt a.t:active{opacity:.65}
.row .rt b{font-size:1rem}
.row .who{font-size:.8rem;color:var(--muted);font-family:system-ui,sans-serif;margin:.2rem 0}
.row .what{font-size:.95rem;color:#d4d4dc}
.row .out{font-family:system-ui,sans-serif;font-size:.8rem;margin-top:.3rem;color:#f2b8c2}
.tags{display:flex;flex-wrap:wrap;gap:.35rem}
.related a{display:flex;align-items:center;flex-wrap:wrap;gap:.3rem;min-height:44px;padding:.3rem 0;text-decoration:none;border-bottom:1px solid var(--line)}
.related a:active{opacity:.65}
a{overflow-wrap:anywhere}
"""

MEET_JS = """
(function(){
  var links=[].slice.call(document.querySelectorAll('.secnav a'));
  if(!links.length||!('IntersectionObserver' in window))return;
  var secs=links.map(function(a){return document.getElementById(a.getAttribute('href').slice(1));});
  function mark(i){links.forEach(function(a,j){if(j===i)a.setAttribute('aria-current','true');else a.removeAttribute('aria-current');});
    var a=links[i];if(a&&a.scrollIntoView&&a.parentNode.parentNode.scrollWidth>a.parentNode.parentNode.clientWidth){
      var ul=a.parentNode.parentNode;ul.scrollLeft=a.parentNode.offsetLeft-ul.clientWidth/3;}}
  function update(){
    var y=window.innerHeight*0.3,cur=-1;
    secs.forEach(function(s,i){if(s&&s.getBoundingClientRect().top<y)cur=i;});
    mark(cur);
  }
  var tick=false;window.addEventListener('scroll',function(){if(!tick){tick=true;requestAnimationFrame(function(){tick=false;update();});}},{passive:true});
  update();
})();
"""

LINK_LABELS = (("agenda", "City agenda"), ("packet", "Agenda packet"), ("minutes", "Minutes"),
               ("workshop_agenda", "Workshop agenda"), ("workshop_packet", "Workshop packet"),
               ("regular_agenda", "Regular agenda"), ("regular_packet", "Regular packet"),
               ("regular_minutes", "Minutes"))


SOURCE_HOSTS = ("collegeparkga.gov", "municode.com")      # where a city document may live
PART_NAMES = {"workshop": "Workshop", "regular": "Regular session"}


def city_docs(r) -> list:
    """The city's own documents for a meeting, as (label, link) in reading
    order: agenda, packet, minutes, then minutes printed in a later packet."""
    links = r.get("links", {})
    out = [(label, links[k]) for k, label in LINK_LABELS if links.get(k)]
    for m in r.get("minutes_in", []):
        if not m.get("url"):
            continue
        name = f'{PART_NAMES[m["part"]].split()[0]} minutes' if m.get("part") in PART_NAMES else "Minutes"
        label = f'{name}, in the {nice_date(m.get("packet_date", ""), "%b %-d")} packet'
        if m.get("page"):
            label += f' (p. {m["page"]})'
        out.append((label, m["url"] + (f'#page={m["page"]}' if m.get("page") else "")))
    return out


def ordinance_list(r) -> str:
    """Ordinances taken up at a meeting, as a list. Empty when none are recorded."""
    items = []
    for o in r.get("ordinances", []):
        name = f'Ordinance {esc(o.get("number", ""))}' + (f': {esc(o["title"])}' if o.get("title") else "")
        if o.get("url"):
            href = o["url"] + (f'#page={o["page"]}' if o.get("page") else "")
            name = f'<a href="{esc(href)}" target="_blank" rel="noopener">{name}</a>'
        elif o.get("page"):
            name += f' <span class="muted small">(packet p. {esc(o["page"])})</span>'
        items.append(f"<li>{name}</li>")
    return f'<ul class="plain">{"".join(items)}</ul>' if items else ""


TEXT_CSS = """
.ttext{margin-top:1.5rem;max-width:68ch}
.ttext .tp{margin:0 0 1.05rem;line-height:1.75;font-size:1.02rem;overflow-wrap:anywhere}
"""
ORIGIN_NAMES = {"notebooklm": "NotebookLM", "youtube": "YouTube captions, copied by hand"}


def has_timed_transcript(r) -> bool:
    """True when the meeting's report has the full transcript with time marks."""
    return bool(r.get("page")) and (ROOT / r["page"] / "transcript" / "index.html").exists()


def paragraphs(text: str, size: int = 700) -> list:
    """Split transcript text for reading. Machine captions arrive as one long
    run of words, so long blocks are cut at a sentence end, or else a word end."""
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        block = re.sub(r"\s+", " ", block).strip()
        while len(block) > size:
            stop = max(block.rfind(". ", size // 2, size), block.rfind("? ", size // 2, size))
            cut = stop + 1 if stop > 0 else block.rfind(" ", 0, size)
            if cut <= 0:
                cut = size
            out.append(block[:cut].strip())
            block = block[cut:].strip()
        if block:
            out.append(block)
    return out


def text_transcript_page(r, types, file_text: str) -> str:
    """A meeting's words with no time marks, as a plain reading page."""
    t = r["transcript_text"]
    _, rule, words = file_text.partition("\n----\n")      # the file opens with a few lines saying what it is
    words = words if rule else file_text
    tname = types.get(r["type"], r["type"])
    body_name = "College Park BIDA" if r["type"] == "bida" else "College Park City Council"
    h = f'Transcript: {tname}, {nice_date(r["date"], "%B %-d, %Y")}'
    docs = []
    if r.get("video_id"):
        docs.append(f'<a href="https://www.youtube.com/watch?v={esc(r["video_id"])}" target="_blank" rel="noopener">Watch the video</a>')
    if r.get("page"):
        docs.append(f'<a href="/{esc(r["page"])}">CouncilWatch findings</a>')
    if r.get("log"):
        docs.append(f'<a href="/m/{esc(r["slug"])}/">Every topic</a>')
    for label, href in city_docs(r):
        docs.append(f'<a href="{esc(href)}" target="_blank" rel="noopener">{esc(label)}</a>')
    docs.append(f'<a href="/{esc(t["path"])}">Plain text file</a>')
    origin = ORIGIN_NAMES.get(t.get("origin"), "another source")
    caveat = (f"Text only. It has no time marks, so a line here can't be matched to its moment in the video. "
              f"The words come from {origin}" + (f' (source: {t["title"]})' if t.get("title") else "")
              + ". Machine captions can be wrong: check names, votes and figures against the city's minutes before quoting.")
    parts = paragraphs(words)
    count = sum(len(x.split()) for x in parts)
    body = f"""<div class="wrap">
<div class="sans small muted" style="margin-top:1.5rem"><a href="/">Meetings</a> / {nice_date(r["date"], "%Y")}</div>
<h1>{esc(h)}</h1>
<div class="muted">{esc(body_name)} &middot; {count:,} words</div>
<div class="docs">{"".join(docs)}</div>
<div class="caveat">{esc(caveat)}</div>
<div class="ttext">{"".join(f'<p class="tp">{esc(x)}</p>' for x in parts)}</div>
</div>"""
    return shell(f"{h} | Council Watch", body,
                 f"The words spoken at the {tname} College Park meeting on {nice_date(r['date'], '%B %-d, %Y')}, as text with no time marks.",
                 extra_head=MEET_CSS + TEXT_CSS, nav="meetings")


def _source_link_problem(url) -> str:
    m = re.fullmatch(r"https://([A-Za-z0-9.-]+)(/[^\s\"'<>]*)?", url if isinstance(url, str) else "")
    if not m:
        return "is not a plain https link"
    host = m.group(1).lower()
    if not any(host == h or host.endswith("." + h) for h in SOURCE_HOSTS):
        return f"points at {host}, not one of {', '.join(SOURCE_HOSTS)}"
    return ""


def check_sources(rows) -> list:
    """Problems with the city-document fields in data/meetings.json. An empty
    list means the data is fine. Run by --check, so a bad link can't merge."""
    problems = []
    known = {k for k, _ in LINK_LABELS}
    for r in rows:
        where = f'{r.get("date")} {r.get("type")}'
        for k, url in (r.get("links") or {}).items():
            if k not in known:
                problems.append(f"{where}: links.{k} is not a kind this site knows ({', '.join(sorted(known))}).")
            elif _source_link_problem(url):
                problems.append(f"{where}: links.{k} {_source_link_problem(url)}.")
        for m in r.get("minutes_in") or []:
            pd = m.get("packet_date") if isinstance(m, dict) else None
            if not (isinstance(pd, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", pd)):
                problems.append(f"{where}: minutes_in needs a packet_date like 2026-12-14.")
            elif pd <= str(r.get("date")):
                problems.append(f"{where}: minutes_in packet_date {pd} must be after the meeting.")
            elif _source_link_problem(m.get("url")):
                problems.append(f"{where}: minutes_in link {_source_link_problem(m.get('url'))}.")
        for o in r.get("ordinances") or []:
            if not (isinstance(o, dict) and o.get("number")):
                problems.append(f"{where}: an ordinance has no number.")
            elif o.get("url") and _source_link_problem(o["url"]):
                problems.append(f"{where}: ordinance {o['number']} link {_source_link_problem(o['url'])}.")
        if r.get("transcript_text") is not None:
            want = f'data/transcripts/{r.get("date")}-{r.get("type")}.txt'
            t = r["transcript_text"]
            if not isinstance(t, dict) or t.get("path") != want:
                problems.append(f"{where}: transcript_text needs a path, and it must be {want}.")
    return problems


def meeting_page(r, types, logs) -> str:
    lg = r["log"]
    tname = types.get(r["type"], r["type"])
    body_name = "College Park BIDA" if r["type"] == "bida" else "College Park City Council"
    h = f'{tname}, {nice_date(r["date"], "%B %-d, %Y")}'
    vid = lg.get("video_id") or r.get("video_id")
    docs = []
    if vid:
        docs.append(f'<a href="https://www.youtube.com/watch?v={esc(vid)}" target="_blank" rel="noopener">Watch the video</a>')
    if r.get("page"):
        docs.append(f'<a href="/{esc(r["page"])}">CouncilWatch findings</a>')
        if (ROOT / r["page"] / "transcript" / "index.html").exists():
            docs.append(f'<a href="/{esc(r["page"])}transcript/">Transcript</a>')
    if r.get("transcript_text") and not has_timed_transcript(r):
        docs.append(f'<a href="/m/{esc(r["slug"])}/transcript/">Transcript, text only</a>')
    for label, href in city_docs(r):
        docs.append(f'<a href="{esc(href)}" target="_blank" rel="noopener">{esc(label)}</a>')
    if not city_docs(r):
        docs.append(f'<a href="{AGENDA}" target="_blank" rel="noopener">City Agenda Center</a>')

    caveat = ("Built from the meeting's auto-captions. Names and figures marked [?] were hard to hear; "
              "check them against the city's minutes before quoting.")
    if "findings page only" in lg.get("source", "").lower():
        caveat = "No transcript yet: this page is built from the CouncilWatch findings page, so the topic list is partial."
    notes = "".join(f"<div style='margin-top:.4rem'>{inline(n)}</div>" for n in lg.get("notes", []))

    jump = "".join(
        f'<li><a class="t" href="{esc(t["url"])}" target="_blank" rel="noopener">{esc(t["time"])}</a> '
        f'<a class="i" href="#t{i}">{esc(plain(t["topic"]))}</a></li>' for i, t in enumerate(lg["topics"]))
    rows_html = "".join(
        f'<div class="row" id="t{i}"><div class="rt">'
        f'<a class="t" href="{esc(t["url"])}" target="_blank" rel="noopener">{esc(t["time"])}</a>'
        f'<b>{inline(t["topic"])}</b></div>'
        + (f'<div class="who">{inline(t["who"])}</div>' if t["who"] else "")
        + f'<div class="what">{inline(t["what"])}</div>'
        + (f'<div class="out">{inline(t["outcome"])}</div>' if t["outcome"] and t["outcome"] != "n/a" else "")
        + "</div>" for i, t in enumerate(lg["topics"]))

    pic = thumb({**r, "video_id": vid})
    hero = (f'<a class="hero" href="https://www.youtube.com/watch?v={esc(vid)}" target="_blank" rel="noopener">'
            f'<img src="{esc(pic)}" alt="" width="640" height="360" decoding="async">'
            f'<span>&#9654; Watch the meeting</span></a>') if pic else ""
    mine = set(lg["tags"])
    rel = sorted(((len(mine & set(o["tags"])), o) for o in logs.values()
                  if o["slug"] != lg["slug"] and len(mine & set(o["tags"])) >= 3),
                 key=lambda x: (-x[0], x[1]["date"]))
    related = "".join(
        f'<a href="/m/{o["slug"]}/">{nice_date(o["date"])}, {esc(types.get(o["type"], o["type"]))} '
        f'<span class="muted small">({n} shared topics)</span></a>' for n, o in rel[:6])

    votes = "".join(f"<li>{inline(v)}</li>" for v in lg["votes"]) or "<li class='muted'>No votes captured.</li>"
    money = "".join(f"<li>{inline(v)}</li>" for v in lg["money"]) or "<li class='muted'>None captured.</li>"
    tagchips = "".join(f'<a class="chip" href="/topics/{slugify(t)}/">{esc(t)}</a>' for t in lg["tags"])
    sections = [("glance", "At a glance"), ("jump", "Jump to"), ("topics", f'Every topic ({len(lg["topics"])})'),
                ("votes", "Votes"), ("money", "Money")] + ([("ordinances", "Ordinances")] if ordinance_list(r) else []) + [
                ("tags", "Topics")] + ([("related", "Related")] if related else [])
    secnav = "".join(f'<li><a href="#{k}">{esc(v)}</a></li>' for k, v in sections)
    body = f"""<div class="wrap">
<div class="sans small muted" style="margin-top:1.5rem"><a href="/">Meetings</a> / {nice_date(r["date"], "%Y")}</div>
<h1>{esc(h)}</h1>
<div class="muted">{esc(body_name)}{(" · " + esc(lg["length"])) if lg.get("length") else ""}</div>
{hero}<div class="docs">{"".join(docs)}</div>
<div class="caveat">{esc(caveat)}{notes}</div>
<nav class="secnav" aria-label="On this page"><ul>{secnav}</ul></nav>
<h2 id="glance">At a glance</h2>
<ul class="glance">{"".join(f"<li>{inline(g)}</li>" for g in lg["glance"])}</ul>
<h2 id="jump">Jump to a topic ({len(lg["topics"])})</h2>
<ul class="jump">{jump}</ul>
<h2 id="topics">Every topic, in order</h2>
{rows_html}
<h2 id="votes">Votes</h2>
<ul class="plain">{votes}</ul>
<h2 id="money">Money mentioned</h2>
<ul class="plain">{money}</ul>{(chr(10) + '<h2 id="ordinances">Ordinances</h2>' + chr(10) + ordinance_list(r)) if ordinance_list(r) else ''}
<h2 id="tags">Topics</h2>
<div class="tags">{tagchips}</div>
{('<h2 id="related">Related meetings</h2><div class="related">' + related + '</div>') if related else ''}
</div>
<script>{MEET_JS}</script>"""
    return shell(f"{h} | Council Watch", body,
                 f"Every topic from the {h} College Park meeting, each linked to its moment in the video.",
                 extra_head=MEET_CSS, nav="meetings")


# ---------- topic pages ----------

TOPIC_CSS = """
.line{display:grid;grid-template-columns:7.5rem 1fr;gap:1rem;padding:.8rem 0;border-top:1px solid var(--line)}
.line .d{font-family:system-ui,sans-serif;font-size:.85rem}
.line .d a{text-decoration:none;color:var(--red);font-weight:700;display:inline-flex;align-items:center;min-height:44px}
.line .d a:active,.list a:active{opacity:.65}
.line .d div{color:var(--muted);font-size:.75rem}
.list a{display:flex;align-items:center;min-height:44px;padding:.3rem 0;border-top:1px solid var(--line);text-decoration:none}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:.6rem;margin-top:1rem}
.grid a{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:.7rem .9rem;text-decoration:none;transition:transform 100ms ease-out,background-color 100ms ease-out}
.grid a:active{transform:scale(.98);background:#181822}
.grid a span{display:block;color:var(--muted);font-size:.8rem;font-family:system-ui,sans-serif}
@media (max-width:560px){.line{grid-template-columns:1fr;gap:.2rem}}
"""


def topic_pages(types, logs, threads) -> dict:
    by_tag = {}
    for lg in logs.values():
        for t in lg["tags"]:
            by_tag.setdefault(t, {"logs": [], "lines": []})["logs"].append(lg)
    for th in threads:
        if th["slug"] in logs and th["tag"] in by_tag:
            by_tag[th["tag"]]["lines"].append(th)
    pages = {}
    for tag, d in by_tag.items():
        lines = sorted(d["lines"], key=lambda x: x["slug"])
        lines_html = "".join(
            f'<div class="line"><div class="d"><a href="/m/{th["slug"]}/">{nice_date(logs[th["slug"]]["date"])}</a>'
            f'<div>{esc(types.get(logs[th["slug"]]["type"], ""))}</div></div><div>{inline(th["text"])}</div></div>'
            for th in lines)
        meets = sorted(d["logs"], key=lambda x: x["date"], reverse=True)
        list_html = "".join(
            f'<a href="/m/{lg["slug"]}/">{nice_date(lg["date"])}, {esc(types.get(lg["type"], lg["type"]))}</a>'
            for lg in meets)
        moved = ('<h2>How it moved, meeting by meeting</h2>' + lines_html) if lines_html else ''
        body = f"""<div class="wrap">
<div class="sans small muted" style="margin-top:1.5rem"><a href="/topics/">Topics</a></div>
<h1>{esc(tag)}</h1>
<div class="muted">{len(meets)} logged meetings touched this subject.</div>
{moved}
<h2>Every logged meeting on this subject</h2>
<div class="list">{list_html}</div>
</div>"""
        pages[f"topics/{slugify(tag)}/index.html"] = shell(
            f"{tag} | Council Watch", body, f"{tag} across College Park council meetings.", extra_head=TOPIC_CSS, nav="topics")
    grid = "".join(
        f'<a href="/topics/{slugify(t)}/">{esc(t)}<span>{len(d["logs"])} meetings</span></a>'
        for t, d in sorted(by_tag.items(), key=lambda kv: (-len(kv[1]["logs"]), kv[0])))
    pages["topics/index.html"] = shell(
        "Topics | Council Watch",
        '<div class="wrap"><h1>Topics</h1><div class="muted">Every subject that has come up in a logged meeting. '
        f'Pick one to follow it across meetings.</div><div class="grid">{grid}</div></div>',
        "Every subject across College Park council meetings.", extra_head=TOPIC_CSS, nav="topics")
    return pages


def search_index(types, logs) -> list:
    out = []
    for lg in sorted(logs.values(), key=lambda x: x["date"], reverse=True):
        for t in lg["topics"]:
            topic, what = plain(t["topic"]), plain(t["what"])
            out.append({"m": lg["slug"], "d": nice_date(lg["date"]), "k": types.get(lg["type"], lg["type"]),
                        "time": t["time"], "url": t["url"], "topic": topic, "what": what,
                        "s": f'{topic} {what} {plain(t["who"])} {plain(t["outcome"])}'.lower()})
    return out


# ---------- main ----------

def build() -> tuple[dict, list]:
    types, rows, logs, threads, warnings = load()
    pages = {"index.html": home(types, rows, logs)}
    for r in rows:
        if r.get("log"):
            pages[f'm/{r["slug"]}/index.html'] = meeting_page(r, types, logs)
    for r in rows:
        if r.get("transcript_text"):
            text = (ROOT / r["transcript_text"]["path"]).read_text(encoding="utf-8")
            pages[f'm/{r["slug"]}/transcript/index.html'] = text_transcript_page(r, types, text)
    pages.update(topic_pages(types, logs, threads))
    pages["data/search.json"] = json.dumps(search_index(types, logs), ensure_ascii=False,
                                           separators=(",", ":")) + "\n"
    return pages, warnings


def main() -> None:
    pages, warnings = build()
    for w in warnings:
        print("warning:", w, file=sys.stderr)
    problems = check_sources(json.loads((DATA / "meetings.json").read_text())["meetings"])
    for w in problems:
        print("data problem:", w, file=sys.stderr)
    if problems and "--check" in sys.argv:
        sys.exit(f"data/meetings.json has {len(problems)} problem(s) with city document links. Fix them and run again.")
    stale = [p for p, c in pages.items() if not (ROOT / p).exists() or (ROOT / p).read_text() != c]
    if "--check" in sys.argv:
        if stale:
            sys.exit("Out of date: " + ", ".join(stale) + ". Run: python3 scripts/build_index.py")
        print("All pages are up to date.")
        return
    for p in stale:
        (ROOT / p).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / p).write_text(pages[p])
    tagged = add_notice_everywhere()
    print(f"{len(pages)} pages built, {len(stale)} changed, notice added to {tagged}.")


NOTICE_TAG = '<script src="/assets/notice.js" defer></script>'


def add_notice_everywhere() -> int:
    """Make sure every published page loads the shared AI and corrections notice,
    including meeting pages the publishing pipeline writes."""
    n = 0
    for f in ROOT.rglob("index.html"):
        if ".git" in f.parts:
            continue
        html = f.read_text(encoding="utf-8")
        if NOTICE_TAG in html or "</body>" not in html:
            continue
        i = html.rfind("</body>")
        f.write_text(html[:i] + NOTICE_TAG + html[i:], encoding="utf-8")
        n += 1
    return n


if __name__ == "__main__":
    main()
