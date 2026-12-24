"""Tests for scripts/watch_city.py: reading the city's Agenda Center listing
and merging it into data/meetings.json without overwriting anything.

Run:  python3 -m unittest discover -s tests
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import watch_city  # noqa: E402

PAGE = (ROOT / "tests" / "fixtures" / "agendacenter_sample.html").read_text()
CITY = "https://www.collegeparkga.gov/AgendaCenter/ViewFile"


def data():
    return {"about": "test", "sources": {}, "types": {"regular": "Regular Session", "special": "Special Called Meeting",
            "retreat": "Council Retreat", "workshop": "Workshop", "combined": "Workshop and Regular Session",
            "budget": "Budget Workshop"},
            "meetings": [
                {"date": "2026-01-09", "type": "retreat", "city": True},
                {"date": "2026-06-15", "type": "regular", "city": True, "video_id": "ygE0-yFNfJg"},
                {"date": "2026-10-19", "type": "regular", "city": True,
                 "links": {"packet": "https://www.collegeparkga.gov/approved-by-hand"},
                 "minutes_in": [{"packet_date": "2026-11-02", "url": f"{CITY}/Agenda/_11022026-529", "page": 12}],
                 "ordinances": [{"number": "2026-20", "title": "Kept"}]},
                {"date": "2026-12-14", "type": "combined", "city": False, "video_id": "R9F5rldYZc4"},
            ]}


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.items = {(i["date"], i["type"], i["kind"]): i for i in watch_city.parse_agenda_center(PAGE)}

    def test_packet_listed_first_is_not_taken_for_the_agenda(self):
        self.assertEqual(self.items[("2026-06-15", "regular", "agenda_url")]["url"], f"{CITY}/Agenda/_06152026-485")
        self.assertEqual(self.items[("2026-06-15", "regular", "packet_url")]["url"], f"{CITY}/Agenda/_06152026-484")

    def test_agenda_packet_minutes(self):
        self.assertEqual(self.items[("2026-12-14", "regular", "agenda_url")]["url"], f"{CITY}/Agenda/_12142026-541")
        self.assertEqual(self.items[("2026-12-14", "regular", "packet_url")]["url"], f"{CITY}/Agenda/_12142026-542")
        self.assertEqual(self.items[("2026-12-14", "regular", "minutes_url")]["url"], f"{CITY}/Minutes/_12142026-541")
        self.assertEqual(self.items[("2026-12-14", "workshop", "packet_url")]["url"], f"{CITY}/Agenda/_12142026-540")

    def test_retreat_listed_under_special_called_is_a_retreat(self):
        self.assertIn(("2026-01-09", "retreat", "agenda_url"), self.items)
        self.assertFalse([k for k in self.items if k[0] == "2026-01-09" and k[1] == "special"])

    def test_file_titled_minutes_is_minutes(self):
        self.assertIn(("2026-05-21", "budget", "minutes_url"), self.items)
        self.assertNotIn(("2026-05-21", "budget", "agenda_url"), self.items)

    def test_other_boards_are_left_out_and_cancelled_is_flagged(self):
        self.assertFalse([k for k in self.items if k[0] == "2026-12-15"])
        self.assertTrue(self.items[("2026-10-05", "workshop", "agenda_url")]["cancelled"])

    def test_one_item_per_file(self):
        urls = [i["url"] for i in watch_city.parse_agenda_center(PAGE)]
        self.assertEqual(len(urls), len(set(urls)))


class MergeTest(unittest.TestCase):
    def setUp(self):
        self.d = data()
        self.changes = watch_city.merge(self.d, watch_city.parse_agenda_center(PAGE), [])
        self.rows = {(r["date"], r["type"]): r for r in self.d["meetings"]}

    def test_links_land_on_the_right_rows(self):
        june = self.rows[("2026-06-15", "regular")]["links"]
        self.assertTrue(june["agenda"].endswith("-485") and june["packet"].endswith("-484") and june["minutes"].endswith("-485"))
        dec = self.rows[("2026-12-14", "combined")]["links"]
        self.assertEqual(set(dec), {"regular_agenda", "regular_packet", "regular_minutes", "workshop_agenda", "workshop_packet"})

    def test_no_second_row_for_the_retreat(self):
        self.assertEqual([k for k in self.rows if k[0] == "2026-01-09"], [("2026-01-09", "retreat")])
        self.assertTrue(self.rows[("2026-01-09", "retreat")]["links"]["agenda"].endswith("-415"))

    def test_nothing_already_recorded_is_overwritten(self):
        oct_ = self.rows[("2026-10-19", "regular")]
        self.assertEqual(oct_["links"]["packet"], "https://www.collegeparkga.gov/approved-by-hand")
        self.assertTrue(oct_["links"]["agenda"].endswith("-522"))
        self.assertEqual(oct_["minutes_in"][0]["page"], 12)
        self.assertEqual(oct_["ordinances"], [{"number": "2026-20", "title": "Kept"}])

    def test_file_layout_round_trips(self):
        self.assertEqual(json.loads(watch_city.dump(self.d)), self.d)

    def test_second_run_changes_nothing(self):
        before = watch_city.dump(self.d)
        self.d["sources"].pop("city_list_checked", None)
        again = watch_city.merge(self.d, watch_city.parse_agenda_center(PAGE), [])
        self.assertEqual(again, [])
        self.assertEqual(watch_city.dump(self.d), before)


if __name__ == "__main__":
    unittest.main()
