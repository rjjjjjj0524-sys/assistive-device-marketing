import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import update_data


class FakeResponse:
    def __init__(self, content):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.content


class OfficialExhibitionTests(unittest.TestCase):
    def test_curated_data_contains_official_sites_and_required_fields(self):
        self.assertGreaterEqual(len(update_data.OFFICIAL_EXHIBITIONS), 14)
        expected_fields = {"title", "country", "city", "event_date", "tags", "link"}
        for event in update_data.OFFICIAL_EXHIBITIONS:
            with self.subTest(title=event["title"]):
                self.assertEqual(set(event), expected_fields)
                self.assertTrue(event["link"].startswith("https://"))
                self.assertTrue(event["tags"])
                self.assertTrue(set(event["tags"]).issubset(update_data.TOPIC_KEYWORDS))

    def test_initial_json_matches_the_curated_official_directory(self):
        payload = json.loads(update_data.DATA_FILE.read_text(encoding="utf-8"))
        self.assertEqual(len(payload["events"]), len(update_data.OFFICIAL_EXHIBITIONS))
        self.assertEqual(payload["events"], list(update_data.OFFICIAL_EXHIBITIONS))

    def test_extracts_next_event_dates_from_official_jsonld(self):
        parser = update_data.OfficialPageParser()
        parser.feed("""<html><script type="application/ld+json">
          {"@type":"Event","name":"Care Expo 2099",
           "startDate":"2099-05-13","endDate":"2099-05-16"}
        </script></html>""")

        self.assertEqual(
            update_data.event_page_date(parser),
            "2099-05-13 ~ 2099-05-16",
        )

    def test_extracts_official_date_ranges_from_html_text(self):
        parser = update_data.OfficialPageParser()
        parser.feed("<p>Next edition: May 13–16, 2099</p>")
        self.assertEqual(
            update_data.event_page_date(parser),
            "2099-05-13 ~ 2099-05-16",
        )

    def test_extracts_official_city_and_country_from_event_location(self):
        parser = update_data.OfficialPageParser()
        parser.feed("""<script type="application/ld+json">
          {"@type":"Event","location":{"@type":"Place",
           "address":{"addressLocality":"Tokyo","addressCountry":"Japan"}}}
        </script>""")
        self.assertEqual(update_data.structured_location(parser), ("日本", "Tokyo"))

    def test_no_confirmed_date_keeps_curated_event_and_official_link(self):
        event = update_data.OFFICIAL_EXHIBITIONS[0]
        with patch.object(update_data, "urlopen", side_effect=OSError("offline")):
            refreshed = update_data.refresh_event(event)

        self.assertEqual(refreshed["event_date"], update_data.UNKNOWN_DATE)
        self.assertEqual(refreshed["link"], event["link"])
        self.assertEqual(refreshed["title"], event["title"])

    def test_successful_refresh_keeps_only_event_site_fields_and_topics(self):
        event = update_data.OFFICIAL_EXHIBITIONS[0]
        html = b"""<html><head>
          <meta name="description" content="Assistive technology and rehabilitation">
          </head><body>
          <script type="application/ld+json">
            {"@type":"Event","startDate":"2099-05-13","endDate":"2099-05-16"}
          </script>
          </body></html>"""

        with patch.object(update_data, "urlopen", return_value=FakeResponse(html)):
            refreshed = update_data.fetch_official_page(event)

        self.assertEqual(
            set(refreshed),
            {"title", "country", "city", "event_date", "tags", "link"},
        )
        self.assertEqual(refreshed["tags"], ["輔具", "長照"])
        self.assertEqual(refreshed["event_date"], "2099-05-13 ~ 2099-05-16")
        self.assertEqual(refreshed["link"], event["link"])

    def test_main_writes_nonempty_official_exhibition_data_on_network_failures(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "data.json"
            with (
                patch.object(update_data, "DATA_FILE", output),
                patch.object(update_data, "urlopen", side_effect=OSError("offline")),
            ):
                update_data.main()
            payload = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(len(payload["events"]), len(update_data.OFFICIAL_EXHIBITIONS))
        self.assertTrue(payload["updatedAt"])
        self.assertEqual(payload["events"][0]["title"], "ATLife 臺灣輔具暨長期照護大展")


if __name__ == "__main__":
    unittest.main()
