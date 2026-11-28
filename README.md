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

## The meetings list

`data/meetings.json` is the list of every College Park meeting CouncilWatch tracks: one row per meeting, with the real date and type (regular session, workshop, special called, budget, retreat) taken from the city's Agenda Center or the YouTube title, and the CouncilWatch page when one exists.

The index page is built from it:

```
python3 scripts/build_index.py          # rebuild index.html
python3 scripts/build_index.py --check  # fail if index.html is out of date
```

- Each meeting gets one card, labeled with its real date and type.
- Re-published copies of the same video are listed under `duplicates` and left off the index. Their pages stay online so old links keep working.
- City meetings with no page yet show under "Not on CouncilWatch yet".
- A page the admin app publishes that isn't in the list still gets a card, plus a warning to add its row. If the admin app rewrites `index.html`, running the script again restores the list.
