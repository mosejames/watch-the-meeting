# Watch the Meeting

**College Park City Council — March 2, 2026**

An interactive accountability page that documents key moments from the College Park City Council meeting on March 2, 2026. Each finding is timestamped and linked directly to the [official city YouTube video](https://www.youtube.com/live/wupGM588Gnk).

## What's Here

- `index.html` — Single-page site with 13 documented findings across 4 tiers
- Each finding card includes context, key quotes, and a clickable video thumbnail that opens YouTube at the exact moment

## Tiers

| Tier | Category | Findings |
|------|----------|----------|
| 1 (Red) | Direct Financial Violations | Funeral payment, gift cards, $10K spending violations, overpayment |
| 2 (Gold) | Structural Power Plays | Mayor restrictions, consent agenda, retroactive approvals, CM search |
| 3 (Navy) | Public Testimony | Procurement testimony, business owner request, short-term rentals |
| Context | Background | $30M debt, staff salaries, bereavement fund, misinformation narrative |

## Deploy

This is a static single-file site. Enable GitHub Pages from `main` branch, root (`/`), and it's live.

## Source

All content sourced from the [City of College Park official YouTube channel](https://www.youtube.com/live/wupGM588Gnk).

---

*Part of the [CP Money Trail](https://cpmoneytrail.com) project.*

## The meetings list and pages

`data/meetings.json` is the list of every College Park meeting CouncilWatch tracks: one row per meeting, with the real date and type (regular session, workshop, special called, budget, retreat) taken from the city's Agenda Center or the YouTube title, and the CouncilWatch findings page when one exists. `scripts/watch_city.py` keeps it current every morning (see `.github/workflows/watch-city.yml`).

A row can also carry the city's own documents for that meeting:

- `links`: the agenda, packet and minutes files on the city's Agenda Center (`agenda`, `packet`, `minutes`; a combined workshop and regular row uses `workshop_` and `regular_` in front).
- `minutes_in`: where the meeting's minutes are printed inside a later packet. The city puts the last meeting's minutes in the next packet, so this is often the first place they appear. Each entry has `packet_date`, `url`, and optionally `page` and `part` (`workshop` or `regular`).
- `ordinances`: ordinances taken up at the meeting. Each has `number`, and optionally `title`, `url` and `page`.
- `transcript_text`: the meeting's words as plain text with no time marks, for a meeting that has no full transcript here (for example text held in NotebookLM). The entry has `path` (always `data/transcripts/<date>-<type>.txt`), `timed: false`, `origin`, `words` and `added`. The file opens with a few lines saying what it is, a line of dashes, then the words. `build_index.py` turns it into a reading page at `m/<date>-<type>/transcript/`. It cannot link to moments in the video, and reports are never built from it.

These show on the home page cards, on the `m/` meeting pages, and in a "City documents" box on each findings page (`assets/sources.js`). Links must be `https` on `collegeparkga.gov` or `municode.com`; `build_index.py --check` fails on anything else. The city's site turns away scripts, so `watch_city.py` often cannot read it. The dependable route is the Sources screen in the admin app, where links are pasted in from a browser, reviewed, and approved into this file.

Tests: `python3 -m unittest discover -s tests`

`data/logs/*.json` holds a log of each meeting: every topic in order with a timestamp link, votes, money mentioned and tags. Logs are written in the CouncilWatch Meeting Dossier format (markdown, kept in Google Drive) and imported with:

```
python3 scripts/import_logs.py path/to/dossier/meetings path/to/dossier/threads.md
```

Then build the pages:

```
python3 scripts/build_index.py          # write every page
python3 scripts/build_index.py --check  # fail if any page is out of date
```

What gets built:

- `index.html`: a card for every meeting, grouped by month, each with a frame from the meeting's video, with filters (year, meeting type, topic, coverage) and a search box over every topic of every logged meeting.
- `m/<date>-<type>/`: one page per logged meeting. Video, findings, transcript and city documents at the top, a jump list of every topic, then each topic with its timestamp, who spoke and the outcome, plus votes, money and related meetings.
- `topics/` and `topics/<topic>/`: each subject followed across meetings, in date order.
- `data/search.json`: the search index.

The findings pages under `meetings/` (made by the admin app) are not touched. Re-published copies of the same video are listed under `duplicates` and left off the timeline; their pages stay online so old links keep working. A findings page that isn't in the list yet still shows up, with a warning to add its row. When the admin app publishes a meeting and edits `index.html`, `.github/workflows/rebuild-site.yml` rebuilds the pages right after, so the new meeting appears as a card and the layout stays.

Pictures come from `scripts/video_thumbs.py`, which saves a frame from the middle of each video to `assets/thumbs/`. If that frame is a logo or a blank screen, add the video ID to `assets/thumbs/alternates.txt` to fetch two more frames, then save the one you want as `<video_id>-pick.jpg`.

Public comment speaker lists stay in the Drive dossier and are not published here, because auto-caption names often need checking.
