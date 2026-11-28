#!/usr/bin/env python3
"""Build the CouncilWatch index page from data/meetings.json.

    python3 scripts/build_index.py          # rewrite index.html
    python3 scripts/build_index.py --check  # exit 1 if index.html is out of date

Only the part of index.html between the MEETINGS markers is rewritten, so the
header, styles and The Countdown card stay as they are.

Any folder under meetings/ that meetings.json doesn't mention still gets a card
(dated from its folder name) and a warning, so a page published from the admin
app never disappears from the index.
"""
import html
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "meetings.json"
INDEX = ROOT / "index.html"
START = "<!-- MEETINGS:START (built by scripts/build_index.py from data/meetings.json) -->"
END = "<!-- MEETINGS:END -->"


# Kept with the generated block, not in <head>, so it survives the admin app
# rewriting index.html.
MISSING_CSS = """<style>
.missing { max-width:1000px; margin:3rem auto 0; padding:1.5rem 1rem 0; border-top:1px solid rgba(255,255,255,0.08); }
.missing h2 { font-size:1.2rem; margin-bottom:0.5rem; }
.missing p { color:#888; font-size:0.9rem; line-height:1.5; margin-bottom:1rem; }
.missing a { color:#e0e0e0; }
.missing ul { list-style:none; display:grid; grid-template-columns:repeat(auto-fill, minmax(240px, 1fr)); gap:0.4rem 1.5rem; }
.missing li { font-size:0.9rem; color:#aaa; padding:0.3rem 0; border-bottom:1px solid rgba(255,255,255,0.04); }
.missing .m-date { color:#c41e3a; font-weight:700; font-size:0.8rem; letter-spacing:1px; text-transform:uppercase; margin-right:0.5rem; }
</style>"""


def fmt_date(iso: str) -> str:
    try:
        return date.fromisoformat(iso).strftime("%b %-d, %Y")
    except ValueError:
        return iso


def card(m: dict, types: dict) -> str:
    vid = m.get("video_id", "")
    title = html.escape(m.get("title") or types.get(m["type"], m["type"]))
    label = html.escape(f'{m["date"]} · {types.get(m["type"], m["type"])}')
    thumb = (
        f'\n          <div class="thumb" style="background-image:url(\'https://img.youtube.com/vi/{vid}/hqdefault.jpg\')"></div>'
        if vid else ""
    )
    return (
        f'        <a href="/{m["page"]}" class="card">{thumb}\n'
        f'          <div class="card-body">\n'
        f'            <div class="card-date">{label}</div>\n'
        f'            <div class="card-title">{title}</div>\n'
        f'          </div>\n'
        f'        </a>'
    )


def missing_block(rows: list, types: dict, agenda_url: str) -> str:
    if not rows:
        return ""
    def item(m):
        label = html.escape(types.get(m["type"], m["type"]))
        links = m.get("links", {})
        href = links.get("packet") or links.get("agenda") or links.get("minutes")
        if href:
            label = f'<a href="{html.escape(href)}">{label}</a>'
        return f'      <li><span class="m-date">{fmt_date(m["date"])}</span> {label}</li>'

    items = "\n".join(item(m) for m in rows)
    return (
        '\n</div>\n'
        f'{MISSING_CSS}\n'
        '<div class="missing">\n'
        f'  <h2>Not on CouncilWatch yet ({len(rows)})</h2>\n'
        f'  <p>{rows[0]["date"][:4]} meetings the city has posted that we haven\'t broken down yet. '
        f'Agendas and packets are on the <a href="{html.escape(agenda_url)}">city\'s Agenda Center</a>.</p>\n'
        '  <ul>\n'
        f'{items}\n'
        '  </ul>\n'
    )


def build() -> tuple[str, list]:
    data = json.loads(DATA.read_text())
    types = data["types"]
    meetings = data["meetings"]
    warnings = []

    known = set()
    for m in meetings:
        if m.get("page"):
            known.add(m["page"])
        known.update(m.get("duplicates", []))

    # Pages published by the admin app that meetings.json doesn't know about yet.
    extra = []
    for folder in sorted((ROOT / "meetings").glob("*/*/")):
        if not (folder / "index.html").exists():
            continue
        rel = folder.relative_to(ROOT).as_posix() + "/"
        if rel not in known:
            day, vid = folder.parent.name, folder.name
            warnings.append(f"{rel} is not in data/meetings.json; listed by its folder date ({day}). Add a row to set the real date and type.")
            extra.append({"date": day, "type": "regular", "video_id": vid, "page": rel, "title": f"Council meeting ({vid})"})

    for m in meetings:
        for p in [m.get("page")] + m.get("duplicates", []):
            if p and not (ROOT / p / "index.html").exists():
                warnings.append(f"{p} is listed in data/meetings.json but has no index.html.")

    published = sorted(
        [m for m in meetings if m.get("page")] + extra,
        key=lambda m: (m["date"], m["type"] != "workshop"),
        reverse=True,
    )
    newest_year = max(m["date"][:4] for m in meetings if m.get("city"))
    today = date.today().isoformat()
    missing = sorted(
        (m for m in meetings
         if m.get("city") and not m.get("page") and not m.get("cancelled")
         and m["date"].startswith(newest_year) and m["date"] <= today),
        key=lambda m: (m["date"], m["type"]),
        reverse=True,
    )

    body = "\n".join(card(m, types) for m in published)
    body += missing_block(missing, types, data["sources"]["agenda_center"])
    return body, warnings


def render(current: str, body: str) -> str:
    if START not in current or END not in current:
        # The admin app rewrites index.html without the markers when it
        # publishes. Put them back around its meeting cards.
        first = current.find('<a href="/meetings/')
        foot = current.find('</div>\n<div class="footer">')
        if first == -1 or foot == -1:
            sys.exit("index.html has no MEETINGS markers and no meeting cards to replace.")
        first = current.rfind("\n", 0, first) + 1
        current = current[:first] + START + "\n" + END + "\n" + current[foot:]
    head, rest = current.split(START, 1)
    _, tail = rest.split(END, 1)
    return f"{head}{START}\n{body}\n{END}{tail}"


def main() -> None:
    body, warnings = build()
    for w in warnings:
        print("warning:", w, file=sys.stderr)
    current = INDEX.read_text()
    new = render(current, body)
    if "--check" in sys.argv:
        if new != current:
            sys.exit("index.html is out of date. Run: python3 scripts/build_index.py")
        print("index.html is up to date.")
        return
    INDEX.write_text(new)
    print("index.html rebuilt.")


if __name__ == "__main__":
    main()
