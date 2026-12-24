"""Tests for how scripts/build_index.py shows and checks each meeting's city
documents: agenda, packet, minutes, minutes printed in a later packet, ordinances.

Run:  python3 -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_index  # noqa: E402

CITY = "https://www.collegeparkga.gov/AgendaCenter/ViewFile"
TYPES = {"regular": "Regular Session", "combined": "Workshop and Regular Session"}


def row(**extra):
    r = {"date": "2026-11-16", "type": "regular", "city": True, "slug": "2026-11-16-regular", "log": None}
    r.update(extra)
    return r


class CityDocsTest(unittest.TestCase):
    def test_links_in_reading_order(self):
        r = row(links={"minutes": f"{CITY}/Minutes/_11162026-532", "packet": f"{CITY}/Agenda/_11162026-533",
                       "agenda": f"{CITY}/Agenda/_11162026-532"})
        self.assertEqual([label for label, _ in build_index.city_docs(r)], ["City agenda", "Agenda packet", "Minutes"])

    def test_minutes_printed_in_a_later_packet_open_at_the_page(self):
        r = row(minutes_in=[{"packet_date": "2026-12-14", "url": f"{CITY}/Agenda/_12142026-542", "page": 45}])
        (label, href), = build_index.city_docs(r)
        self.assertEqual(href, f"{CITY}/Agenda/_12142026-542#page=45")
        self.assertIn("Dec 14", label)
        self.assertIn("p. 45", label)

    def test_combined_meeting_names_each_part(self):
        r = row(type="combined", links={"regular_packet": f"{CITY}/Agenda/_12142026-542",
                                        "workshop_packet": f"{CITY}/Agenda/_12142026-540"},
                minutes_in=[{"packet_date": "2027-01-04", "url": f"{CITY}/Agenda/_01042027-550", "part": "workshop"}])
        labels = [label for label, _ in build_index.city_docs(r)]
        self.assertEqual(labels[:2], ["Workshop packet", "Regular packet"])
        self.assertTrue(labels[2].startswith("Workshop minutes"))

    def test_no_documents_no_list(self):
        self.assertEqual(build_index.city_docs(row()), [])


class CardTest(unittest.TestCase):
    def test_card_shows_city_files_only_when_there_are_some(self):
        plain = build_index.meeting_card(row(), TYPES)
        self.assertNotIn("cityfiles", plain)
        card = build_index.meeting_card(row(links={"packet": f"{CITY}/Agenda/_11162026-533"},
                                            ordinances=[{"number": "2026-24", "title": "Amending <Chapter 13>"}]), TYPES)
        self.assertIn('class="cityfiles"', card)
        self.assertIn(f'href="{CITY}/Agenda/_11162026-533"', card)
        self.assertIn("1 ordinance", card)

    def test_ordinance_list_is_escaped(self):
        html = build_index.ordinance_list(row(ordinances=[
            {"number": "2026-24", "title": "Amending <Chapter 13>", "url": f"{CITY}/Agenda/_11162026-533", "page": 131},
            {"number": "2026-25"}]))
        self.assertIn("Amending &lt;Chapter 13&gt;", html)
        self.assertIn(f'href="{CITY}/Agenda/_11162026-533#page=131"', html)
        self.assertIn("2026-25", html)
        self.assertEqual(build_index.ordinance_list(row()), "")


class CheckSourcesTest(unittest.TestCase):
    def test_good_data_has_no_problems(self):
        rows = [row(links={"packet": f"{CITY}/Agenda/_11162026-533"},
                    minutes_in=[{"packet_date": "2026-12-14", "url": f"{CITY}/Agenda/_12142026-542", "page": 45}],
                    ordinances=[{"number": "2026-24", "title": "T", "url": "https://library.municode.com/ga/college_park"}])]
        self.assertEqual(build_index.check_sources(rows), [])

    def test_bad_data_is_named(self):
        rows = [row(links={"packet": "http://www.collegeparkga.gov/x", "agenda": "https://evil.example/x", "surprise": f"{CITY}/x"},
                    minutes_in=[{"packet_date": "2026-11-02", "url": f"{CITY}/Agenda/_1-1"}, {"url": f"{CITY}/Agenda/_1-1"}],
                    ordinances=[{"title": "no number"}, {"number": "2026-1", "url": "javascript:alert(1)"}])]
        problems = "\n".join(build_index.check_sources(rows))
        for needle in ("packet", "agenda", "surprise", "after the meeting", "packet_date", "number", "2026-1"):
            self.assertIn(needle, problems)
        self.assertEqual(len(build_index.check_sources(rows)), 7)

    def test_the_real_list_is_clean(self):
        import json
        rows = json.loads((ROOT / "data" / "meetings.json").read_text())["meetings"]
        self.assertEqual(build_index.check_sources(rows), [])


TEXT = {"path": "data/transcripts/2026-11-16-regular.txt", "timed": False, "origin": "notebooklm", "words": 4,
        "sha": "0123456789abcdef", "added": "2026-12-23", "title": "Regular Session <Nov 16>"}
FILE = ("College Park City Council: Regular Session, November 16, 2026\n"
        "Transcript text with no time marks. Origin: NotebookLM.\n----\n"
        "the council will come to order <b>madam clerk</b>\n\n" + "roll call please " * 400)


class TextTranscriptTest(unittest.TestCase):
    def test_page_reads_as_plain_text_with_a_clear_label(self):
        html = build_index.text_transcript_page(row(transcript_text=TEXT, video_id="VkcVcbHzdfs"), TYPES, FILE)
        self.assertIn("no time marks", html)
        self.assertIn("NotebookLM", html)
        self.assertIn("the council will come to order &lt;b&gt;madam clerk&lt;/b&gt;", html)
        self.assertNotIn("<b>madam clerk</b>", html)
        self.assertNotIn("Transcript text with no time marks. Origin", html)      # the file's own heading is not repeated
        self.assertIn("https://www.youtube.com/watch?v=VkcVcbHzdfs", html)
        self.assertNotIn("&t=", html)                                                # no clip links without time marks
        self.assertGreater(html.count('<p class="tp">'), 5)                          # one long run of words is broken up

    def test_long_runs_are_split_at_word_ends(self):
        parts = build_index.paragraphs("alpha beta " * 300 + "\n\nsecond part", size=200)
        self.assertEqual(parts[-1], "second part")
        self.assertTrue(all(len(x) <= 210 and not x.startswith(" ") for x in parts))
        self.assertEqual(" ".join(parts[:-1]).split(), ("alpha beta " * 300).split())

    def test_card_and_meeting_page_link_the_text(self):
        r = row(transcript_text=TEXT, video_id="VkcVcbHzdfs")
        self.assertIn('href="/m/2026-11-16-regular/transcript/"', build_index.meeting_card(r, TYPES))
        self.assertNotIn("/transcript/", build_index.meeting_card(row(video_id="VkcVcbHzdfs"), TYPES))

    def test_checks_name_a_bad_text_entry(self):
        good = [row(transcript_text=TEXT)]
        self.assertEqual(build_index.check_sources(good), [])
        bad = [row(transcript_text=dict(TEXT, path="../secrets.txt")), row(transcript_text="yes"),
               row(transcript_text=dict(TEXT, path="data/transcripts/2026-01-01-regular.txt"))]
        self.assertEqual(len(build_index.check_sources(bad)), 3)


if __name__ == "__main__":
    unittest.main()
