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
        self.assertGreaterEqual(len(update_data.OFFICIAL_EXHIBITIONS), 27)
        expected_fields = {"title", "country", "city", "event_date", "tags", "link"}
        for event in update_data.OFFICIAL_EXHIBITIONS:
            with self.subTest(title=event["title"]):
                self.assertEqual(set(event), expected_fields)
                self.assertTrue(event["link"].startswith("https://"))
                self.assertTrue(event["tags"])
                self.assertTrue(set(event["tags"]).issubset(update_data.TOPIC_KEYWORDS))

    def test_initial_json_matches_the_curated_official_directory(self):
        payload = json.loads(update_data.DATA_FILE.read_text(encoding="utf-8"))
        self.assertIsNone(payload["updatedAt"])
        self.assertEqual(len(payload["events"]), len(update_data.OFFICIAL_EXHIBITIONS))
        for saved, curated in zip(payload["events"], update_data.OFFICIAL_EXHIBITIONS):
            for key, value in curated.items():
                self.assertEqual(saved[key], value)
            self.assertIn("website_status", saved)

    def test_global_sources_are_assigned_to_continent_batches(self):
        country_batches = {
            country
            for countries in update_data.SOURCE_BATCHES.values()
            for country in countries
        }
        exhibition_countries = {event["country"] for event in update_data.OFFICIAL_EXHIBITIONS}
        self.assertEqual(exhibition_countries - country_batches, set())
        self.assertIn("阿聯酋 (杜拜)", country_batches)
        self.assertIn("英國", country_batches)
        self.assertIn("瑞士", country_batches)

    def test_dubai_event_location_is_normalized_to_explicit_country(self):
        parser = update_data.OfficialPageParser()
        parser.feed("""<script type="application/ld+json">
          {"@type":"Event","location":{"@type":"Place",
           "address":{"addressLocality":"Dubai",
           "addressCountry":"United Arab Emirates"}}}
        </script>""")
        self.assertEqual(
            update_data.structured_location(parser),
            ("阿聯酋 (杜拜)", "Dubai"),
        )

    def test_uae_and_global_country_keywords_are_explicit(self):
        keywords = (
            "Dubai", "杜拜", "UAE", "阿聯酋", "United Arab Emirates",
            "Arab Health", "WHX Dubai",
        )
        for keyword in keywords:
            with self.subTest(keyword=keyword):
                self.assertEqual(
                    update_data.detect_country(keyword, "其他國家"),
                    "阿聯酋 (杜拜)",
                )
        self.assertEqual(update_data.detect_country("Naidex London", ""), "英國")
        self.assertEqual(update_data.detect_country("Swiss Medtech Expo", "瑞士"), "瑞士")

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

    def test_extracts_japanese_official_date_ranges(self):
        parser = update_data.OfficialPageParser()
        parser.feed("<p>2027年5月13日～16日</p>")
        self.assertEqual(
            update_data.event_page_date(parser),
            "2027-05-13 ~ 2027-05-16",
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
            {"title", "country", "city", "event_date", "tags", "link", "website_status"},
        )
        self.assertEqual(refreshed["tags"], ["輔具", "長照"])
        self.assertEqual(refreshed["event_date"], "2099-05-13 ~ 2099-05-16")
        self.assertEqual(refreshed["link"], event["link"])
        self.assertEqual(refreshed["website_status"], "可連線")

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
        self.assertEqual(
            {event["title"] for event in payload["events"]},
            {event["title"] for event in update_data.OFFICIAL_EXHIBITIONS},
        )
        self.assertEqual(len(payload["events"]), len(update_data.OFFICIAL_EXHIBITIONS))


if __name__ == "__main__":
    unittest.main()
