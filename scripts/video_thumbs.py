#!/usr/bin/env python3
"""Give every meeting with a video a picture from that video.

    python3 scripts/video_thumbs.py                 # download missing pictures
    python3 scripts/video_thumbs.py --list-channel  # also look up video IDs for
                                                    # meetings that have none

Pictures come from YouTube's own image server (i.ytimg.com): the video's
thumbnail, saved as assets/thumbs/<video_id>.jpg, and a frame from the middle
of the video, saved as assets/thumbs/<video_id>-mid.jpg. Files that already
exist are left alone, so a picture can be swapped by hand: save the frame you
want as assets/thumbs/<video_id>-pick.jpg and the site uses it first.

When the middle frame is a logo or a blank screen, list the video ID in
assets/thumbs/alternates.txt (one per line). The next run saves two more
frames, from about a quarter and three quarters of the way in, as
<video_id>-q1.jpg and <video_id>-q3.jpg, to pick from.

--list-channel reads the full list of the city's videos with yt-dlp (the
YouTube feed only shows the latest 15) and fills in video_id on rows of
data/meetings.json that have none. It never adds or removes rows, and never
changes a video_id that is already set. Install it first: pip install yt-dlp.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from watch_city import CHANNEL_ID, DATA, UA, date_from_title, dump, find_row, type_from_title  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
THUMBS = ROOT / "assets" / "thumbs"
CHANNEL_TABS = [f"https://www.youtube.com/channel/{CHANNEL_ID}/{tab}" for tab in ("streams", "videos")]


def get(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()
    except urllib.error.HTTPError:
        return None


def save_thumbs(vid: str) -> list[str]:
    """Download the thumbnail and a mid-video frame. Returns what was saved."""
    saved = []
    wanted = {
        f"{vid}.jpg": ["sddefault.jpg", "hqdefault.jpg"],
        f"{vid}-mid.jpg": ["hq2.jpg", "2.jpg"],
    }
    for name, sources in wanted.items():
        dest = THUMBS / name
        if dest.exists():
            continue
        for src in sources:
            data = get(f"https://i.ytimg.com/vi/{vid}/{src}")
            # YouTube answers a missing size with a small grey placeholder
            if data and len(data) > 2000:
                dest.write_bytes(data)
                saved.append(name)
                break
    return saved


def channel_videos() -> list[dict]:
    import yt_dlp  # only needed for --list-channel

    out, seen = [], set()
    opts = {"extract_flat": True, "quiet": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        for url in CHANNEL_TABS:
            try:
                info = ydl.extract_info(url, download=False)
            except Exception as e:  # noqa: BLE001
                print(f"Could not list {url}: {e}", file=sys.stderr)
                continue
            for e in info.get("entries") or []:
                vid, title = e.get("id"), e.get("title") or ""
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                typ = type_from_title(title)
                d = date_from_title(title, "")
                out.append({"video_id": vid, "title": title, "date": d, "type": typ})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list-channel", action="store_true")
    ap.add_argument("--save-list", default="", help="write the channel's video list here (JSON)")
    args = ap.parse_args()

    data = json.loads(DATA.read_text())
    rows = data["meetings"]
    lines = []

    if args.list_channel:
        vids = channel_videos()
        if args.save_list:
            Path(args.save_list).write_text(json.dumps(vids, indent=1, ensure_ascii=False))
        used = {r.get("video_id") for r in rows if r.get("video_id")}
        filled = 0
        for v in vids:
            if not v["date"] or not v["type"] or v["video_id"] in used:
                continue
            r = find_row(rows, v["date"], v["type"])
            if r is None and v["type"] == "combined":
                r = find_row(rows, v["date"], "regular")
            if r is not None and not r.get("video_id"):
                r["video_id"] = v["video_id"]
                r.setdefault("title", v["title"])
                used.add(v["video_id"])
                filled += 1
                lines.append(f"- Video found for {v['date']} {v['type']}: {v['video_id']}")
        lines.insert(0, f"Channel videos listed: {len(vids)}. Meetings given a video: {filled}.")
        if filled:
            DATA.write_text(dump(data))

    THUMBS.mkdir(parents=True, exist_ok=True)
    alt_file = THUMBS / "alternates.txt"
    alts = [l.strip() for l in alt_file.read_text().splitlines()
            if l.strip() and not l.startswith("#")] if alt_file.exists() else []
    got = 0
    for vid in alts:
        for src, name in (("hq1.jpg", f"{vid}-q1.jpg"), ("hq3.jpg", f"{vid}-q3.jpg")):
            dest = THUMBS / name
            if not dest.exists() and not (THUMBS / f"{vid}-pick.jpg").exists():
                data = get(f"https://i.ytimg.com/vi/{vid}/{src}")
                if data and len(data) > 2000:
                    dest.write_bytes(data)
                    got += 1
    for r in rows:
        if r.get("video_id"):
            s = save_thumbs(r["video_id"])
            got += len(s)
    lines.append(f"Pictures downloaded: {got}.")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
