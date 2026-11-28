#!/usr/bin/env python3
"""Turn meeting logs (markdown, the CouncilWatch Meeting Dossier format) into
site data.

    python3 scripts/import_logs.py LOGS_DIR [THREADS_MD]

Reads every LOGS_DIR/YYYY-MM-DD-<type>.md and writes data/logs/<same name>.json.
If THREADS_MD is given (the dossier's threads.md), writes data/threads.json:
one line per subject per meeting, used by the topic pages.

The log format is documented in the dossier's SPEC.md: a header list (Video,
CouncilWatch page, Source used, Length), then sections At a glance, Every
topic in order (a table), Votes, Money mentioned, Public comment, Tags.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "logs"


def split_sections(text: str) -> tuple[str, dict]:
    parts = re.split(r"^## +(.+)$", text, flags=re.M)
    head = parts[0]
    sections = {}
    for i in range(1, len(parts), 2):
        sections[parts[i].strip().lower()] = parts[i + 1].strip()
    return head, sections


def bullets(block: str) -> list[str]:
    items, cur = [], None
    for line in block.splitlines():
        if re.match(r"^\s*[-*] ", line):
            if cur:
                items.append(cur.strip())
            cur = re.sub(r"^\s*[-*] ", "", line)
        elif cur is not None and line.strip():
            cur += " " + line.strip()
    if cur:
        items.append(cur.strip())
    return items


def table(block: str) -> list[dict]:
    rows = [l for l in block.splitlines() if l.strip().startswith("|")]
    if len(rows) < 2:
        return []
    def cells(l):
        l = l.strip().strip("|")
        # split on | that is not inside a markdown link's ( )
        out, depth, cur = [], 0, ""
        for ch in l:
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth = max(0, depth - 1)
            if ch == "|" and depth == 0:
                out.append(cur.strip()); cur = ""
            else:
                cur += ch
        out.append(cur.strip())
        return out
    hdr = [h.lower() for h in cells(rows[0])]
    out = []
    for r in rows[2:]:
        c = cells(r)
        c += [""] * (len(hdr) - len(c))
        row = dict(zip(hdr, c))
        m = re.search(r"\[([\d:]+)\]\((https://www\.youtube\.com/watch\?v=[\w-]+&t=(\d+)s)\)", row.get("time", ""))
        out.append({
            "time": m.group(1) if m else row.get("time", ""),
            "seconds": int(m.group(3)) if m else None,
            "url": m.group(2) if m else "",
            "topic": row.get("topic", ""),
            "who": row.get("who spoke", ""),
            "what": row.get("what happened", ""),
            "outcome": row.get("outcome", ""),
        })
    return out


def parse(path: Path) -> dict:
    text = path.read_text()
    head, sec = split_sections(text)
    title = re.search(r"^# +(.+)$", head, re.M).group(1).strip()
    info = {}
    for b in bullets(head):
        k, _, v = b.partition(":")
        info[k.strip().lower()] = v.strip()
    vid = re.search(r"watch\?v=([\w-]+)", info.get("video", ""))
    page = re.search(r"councilwatch\.app/(\S+?/)\s*$", info.get("councilwatch page", "") + " ")
    date, _, typ = path.stem.partition("-")[0], None, None
    m = re.match(r"(\d{4}-\d\d-\d\d)-(\w+)", path.stem)
    tags = [t.strip() for t in re.split(r",\s*(?=[A-Z])", sec.get("tags", "")) if t.strip()]
    return {
        "slug": path.stem,
        "date": m.group(1),
        "type": m.group(2),
        "title": title,
        "video_id": vid.group(1) if vid else "",
        "page": page.group(1) if page else "",
        "source": info.get("source used", ""),
        "length": info.get("length", ""),
        "notes": [v for k, v in info.items() if k.startswith("note") or k.startswith("source notes")],
        "glance": bullets(sec.get("at a glance", "")),
        "topics": table(sec.get("every topic, in order", "")),
        "votes": bullets(sec.get("votes", "")),
        "money": bullets(sec.get("money mentioned", "")),
        "tags": tags,
    }


def parse_threads(path: Path) -> list[dict]:
    out, cur = [], None
    for line in path.read_text().splitlines():
        h = re.match(r"## (\d{4}-\d\d-\d\d) (\w+)", line)
        if h:
            cur = f"{h.group(1)}-{h.group(2).lower()}"
            continue
        t = re.match(r"- ([^:]+): (.*)", line)
        if t and cur:
            out.append({"slug": cur, "tag": t.group(1).strip(), "text": t.group(2).strip()})
    return out


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    n = 0
    for p in sorted(Path(sys.argv[1]).glob("20??-??-??-*.md")):
        d = parse(p)
        (OUT / f"{p.stem}.json").write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
        n += 1
        print(f"{p.stem}: {len(d['topics'])} topics, {len(d['tags'])} tags")
    if len(sys.argv) > 2:
        th = parse_threads(Path(sys.argv[2]))
        (ROOT / "data" / "threads.json").write_text(json.dumps(th, indent=1, ensure_ascii=False) + "\n")
        print(f"threads: {len(th)}")
    print(f"{n} logs imported")


if __name__ == "__main__":
    main()
