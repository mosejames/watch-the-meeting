#!/usr/bin/env python3
"""Watch the city for new council meetings and keep data/meetings.json current.

Reads two public sources:
  - the City of College Park Agenda Center (agendas, packets, minutes)
  - the city's YouTube channel feed (CollegeParkTV23)

For each City Council, Workshop Items, Special Called Meeting, Council Retreat
and Budget Meetings listing it finds, it adds the meeting to data/meetings.json
or fills in links that were missing (agenda, packet, minutes, video). It never
removes rows and never touches a row's page, title, note or duplicates.

    python3 scripts/watch_city.py             # update data/meetings.json
    python3 scripts/watch_city.py --dry-run   # print what would change
    python3 scripts/watch_city.py --save-raw DIR   # also save what was fetched

Writes a short markdown summary of the changes to $GITHUB_STEP_SUMMARY when set,
and to changes.md when --changes-file is given.
"""
import argparse
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "meetings.json"
AGENDA_CENTER = "https://www.collegeparkga.gov/AgendaCenter"
CITY_BASE = "https://www.collegeparkga.gov"
CHANNEL_ID = "UCggBKa8lRgxr0m6ao_Zk89w"
FEED = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
UA = "CouncilWatch meeting watcher (+https://councilwatch.app)"

# Agenda Center category name -> meetings.json type
CATEGORIES = {
    "city council": "regular",
    "workshop items": "workshop",
    "special called meeting": "special",
    "council retreat": "retreat",
    "budget meetings": "budget",
}
# A "combined" row (one video for workshop + regular) stands in for both.
COVERS = {"combined": {"regular", "workshop", "combined"}}

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xml"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def text(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


# ---------- Agenda Center ----------

# Link text that says nothing about the file: the download menu on every row
# reads "Agenda", including on packet rows.
GENERIC_LABELS = {"", "agenda", "agenda pdf", "minutes", "previous versions", "download", "pdf"}


def clean_label(s: str) -> str:
    s = re.sub(r"^agenda center file\s+", "", text(s), flags=re.I)
    s = re.sub(r"\s*(opens in new window|pdf)$", "", s, flags=re.I).strip(" .-")
    return "" if s.lower() in GENERIC_LABELS else s


def parse_agenda_center(page: str) -> list[dict]:
    """Return one item per city file: {date, type, kind, url, label, cancelled}.

    CivicPlus pages put each category under a heading and each file at
    /AgendaCenter/ViewFile/<Agenda|Minutes>/_MMDDYYYY-NNN. The same file is
    linked several times in a row (its title, a "Minutes" icon, a download
    menu that always says "Agenda"), so links are grouped by file and the
    file's own title decides what it is. A packet is its own row whose title
    says "Packet".
    """
    headings = []
    for m in re.finditer(r"<h2[^>]*>(.*?)</h2>", page, re.S | re.I):
        name = text(m.group(1)).lower()
        name = re.sub(r"^\s*(rss|notify me)\s*", "", name)
        for cat, typ in CATEGORIES.items():
            if name.startswith(cat) or name == cat:
                headings.append((m.start(), typ))
                break
        else:
            headings.append((m.start(), None))

    files = {}      # (MMDDYYYY, number) -> {type, labels, paths, cancelled}
    link_re = re.compile(
        r'<a[^>]+href="/AgendaCenter/ViewFile/(?P<kind>Agenda|Minutes)/_(?P<d>\d{8})-(?P<n>\d+)(?:\?[^"]*)?"[^>]*>(?P<label>.*?)</a>',
        re.S | re.I)
    for m in link_re.finditer(page):
        typ = None
        for pos, t in headings:
            if pos < m.start():
                typ = t
            else:
                break
        if not typ:
            continue        # another board, or not under a council heading
        f = files.setdefault((m.group("d"), m.group("n")), {"type": typ, "labels": [], "paths": set(), "cancelled": False})
        f["paths"].add(m.group("kind").capitalize())
        label = clean_label(m.group("label"))
        if label:
            f["labels"].append(label)
        # the words right after the title link sometimes carry "Cancelled"
        if text(page[m.end():m.end() + 300])[:80].lower().startswith("cancel"):
            f["cancelled"] = True

    items = []
    for (d, n), f in files.items():
        try:
            iso = date(int(d[4:]), int(d[:2]), int(d[2:4])).isoformat()
        except ValueError:
            continue
        label = max(f["labels"], key=len) if f["labels"] else ""
        low = label.lower()
        # The city files retreats under Special Called Meeting.
        typ = "retreat" if "retreat" in low else f["type"]
        cancelled = f["cancelled"] or "cancel" in low
        base = {"date": iso, "type": typ, "label": label, "cancelled": cancelled}
        if "Minutes" in f["paths"]:
            items.append({**base, "kind": "minutes_url", "url": f"{CITY_BASE}/AgendaCenter/ViewFile/Minutes/_{d}-{n}"})
        if "Agenda" in f["paths"]:
            kind = "packet_url" if "packet" in low else ("minutes_url" if "minutes" in low else "agenda_url")
            if not (kind == "minutes_url" and "Minutes" in f["paths"]):
                items.append({**base, "kind": kind, "url": f"{CITY_BASE}/AgendaCenter/ViewFile/Agenda/_{d}-{n}"})
    return items


# ---------- YouTube ----------

def date_from_title(title: str, published: str) -> str | None:
    t = title.lower()
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b", t)
    if m:
        y = int(m.group(3))
        y = y + 2000 if y < 100 else y
        return date(y, int(m.group(1)), int(m.group(2))).isoformat()
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})", t)
    if m:
        return date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2))).isoformat()
    return published[:10] if published else None


def type_from_title(title: str) -> str | None:
    t = title.lower()
    if "bida" in t or "development authority" in t:
        return "bida"
    if "special" in t:
        return "special"
    if "budget" in t:
        return "budget"
    if "retreat" in t:
        return "retreat"
    has_ws = "workshop" in t or "work shop" in t or "work session" in t
    has_mtg = "meeting" in t and ("council" in t or "mayor" in t)
    if has_ws and re.search(r"workshop\s+and\s+(regular\s+)?meeting|work shop and", t):
        return "combined"
    if has_ws:
        return "workshop"
    if has_mtg:
        return "regular"
    return None


def parse_feed(xml: str) -> list[dict]:
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    root = ET.fromstring(xml)
    out = []
    for e in root.findall("a:entry", ns):
        vid = e.findtext("yt:videoId", default="", namespaces=ns)
        title = e.findtext("a:title", default="", namespaces=ns)
        published = e.findtext("a:published", default="", namespaces=ns)
        typ = type_from_title(title)
        d = date_from_title(title, published)
        if vid and typ and d:
            out.append({"video_id": vid, "title": title, "date": d, "type": typ})
    return out


# ---------- merge ----------

def find_row(rows: list, d: str, typ: str):
    for r in rows:
        if r["date"] == d and (r["type"] == typ or typ in COVERS.get(r["type"], ())):
            return r
    return None


def merge(data: dict, city: list, videos: list) -> list[str]:
    rows = data["meetings"]
    changes = []
    for it in city:
        r = find_row(rows, it["date"], it["type"])
        if r is None:
            r = {"date": it["date"], "type": it["type"], "city": True}
            rows.append(r)
            changes.append(f"New {data['types'].get(it['type'], it['type'])} on {it['date']} posted by the city.")
        r["city"] = True
        if it["cancelled"] and not r.get("cancelled") and not r.get("page"):
            r["cancelled"] = True
            changes.append(f"{it['date']} {it['type']} is marked cancelled by the city.")
        links = r.setdefault("links", {})
        key = it["kind"].replace("_url", "")
        # A combined row holds both meetings' files; keep them apart by type.
        if r["type"] == "combined" and it["type"] != "combined":
            key = f"{it['type']}_{key}"
        if key not in links:
            links[key] = it["url"]
            if r.get("page") is None or key.endswith("minutes"):
                changes.append(f"{it['date']} {it['type']}: {key.replace('_', ' ')} posted.")
    for v in videos:
        r = find_row(rows, v["date"], v["type"])
        if r is None and v["type"] == "combined":
            r = find_row(rows, v["date"], "regular")
        if r is None:
            if v["type"] == "bida":
                continue
            r = {"date": v["date"], "type": v["type"], "city": False}
            rows.append(r)
        if not r.get("video_id"):
            r["video_id"] = v["video_id"]
            r.setdefault("title", v["title"])
            changes.append(f"Video for {v['date']} {v['type']} is up: https://www.youtube.com/watch?v={v['video_id']}")
    rows.sort(key=lambda r: (r["date"], r["type"]), reverse=False)
    data["sources"]["city_list_checked"] = date.today().isoformat()
    return changes


def dump(data: dict) -> str:
    """Same layout as the hand-written file: one meeting per line."""
    head = {k: v for k, v in data.items() if k != "meetings"}
    body = json.dumps(head, indent=2, ensure_ascii=False)[:-2]
    rows = ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in data["meetings"])
    return body + ',\n  "meetings": [\n' + rows + "\n  ]\n}\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--save-raw", default="")
    ap.add_argument("--changes-file", default="")
    args = ap.parse_args()

    problems = []
    city, videos = [], []
    if args.save_raw:
        Path(args.save_raw).mkdir(parents=True, exist_ok=True)
    try:
        page = fetch(AGENDA_CENTER)
        city = parse_agenda_center(page)
        if args.save_raw:
            Path(args.save_raw, "agendacenter.html").write_text(page)
        if not city:
            problems.append("Agenda Center loaded but no council listings were recognized (the page layout may have changed).")
    except Exception as e:  # noqa: BLE001
        # The city's Cloudflare turns away GitHub's servers (HTTP 403), so on
        # GitHub this half is expected to fail. Agenda Center updates come
        # from a run that can reach the site; YouTube still works here.
        problems.append(f"Could not read the Agenda Center: {e}")
    try:
        feed = fetch(FEED)
        videos = parse_feed(feed)
        if args.save_raw:
            Path(args.save_raw, "youtube.xml").write_text(feed)
    except Exception as e:  # noqa: BLE001
        problems.append(f"Could not read the YouTube feed: {e}")

    data = json.loads(DATA.read_text())
    before = json.dumps(data, sort_keys=True)
    changes = merge(data, city, videos)
    changed = json.dumps(data, sort_keys=True) != before

    lines = [f"City listings found: {len(city)}. Videos in feed recognized: {len(videos)}."]
    lines += [f"- {p}" for p in problems]
    lines += [f"- {c}" for c in changes] or ["- No new meetings, files or videos."]
    report = "\n".join(lines)
    print(report)
    if args.changes_file and changes:
        Path(args.changes_file).write_text("\n".join(f"- {c}" for c in changes) + "\n")
    import os
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("## Council meeting watcher\n\n" + report + "\n")

    if changed and not args.dry_run:
        DATA.write_text(dump(data))
    if problems and not city and not videos:
        sys.exit(1)


if __name__ == "__main__":
    main()
