import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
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


class UpdateDataTests(unittest.TestCase):
    def test_feed_parses_and_filters_by_topic_keywords(self):
        xml = b"""<rss><channel>
          <item>
            <title>Assistive technology innovations in Las Vegas 2027</title>
            <description><![CDATA[<p>New long-term care products.</p>]]></description>
            <link>https://example.test/expo</link>
            <pubDate>Sat, 13 Dec 2025 00:00:00 GMT</pubDate>
          </item>
          <item>
            <title>General health news</title>
            <description>No matching topic terms.</description>
            <link>https://example.test/news</link>
          </item>
        </channel></rss>"""
        feed = {
            "default_country": "其他國家",
            "query_terms": ("exhibition",),
            "locale": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
        }

        with patch.object(update_data, "urlopen", return_value=FakeResponse(xml)):
            records = update_data.fetch_feed(feed)

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["region"], "美國")
        self.assertEqual(records[0]["tags"], ["輔具", "長照"])
        self.assertEqual(records[0]["publishedAt"], "2025-12-13T08:00+08:00")

    def test_topic_matched_result_does_not_need_exhibition_word_in_article(self):
        xml = b"""<rss><channel>
          <item>
            <title>Telemedicine advances for rural communities</title>
            <description>New digital health systems announced.</description>
            <link>https://example.test/telehealth</link>
          </item>
        </channel></rss>"""
        feed = {
            "default_country": "其他國家",
            "query_terms": ("healthcare expo",),
            "locale": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
        }

        with patch.object(update_data, "urlopen", return_value=FakeResponse(xml)):
            records = update_data.fetch_feed(feed)

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["tags"], ["遠距醫療", "智慧醫療"])

    def test_japanese_feed_filters_topics_and_assigns_country(self):
        xml = """<rss><channel>
          <item>
            <title>東京の福祉用具展示会</title>
            <description>遠隔医療と介護の新しい技術</description>
            <link>https://example.test/tokyo</link>
          </item>
          <item>
            <title>東京の観光ニュース</title>
            <description>地域の交通案内</description>
            <link>https://example.test/care</link>
          </item>
          <item>
            <title>大阪の展示会</title>
            <description>医療機器の展示会</description>
            <link>https://example.test/medical</link>
          </item>
        </channel></rss>""".encode()
        feed = {
            "default_country": "日本",
            "query_terms": ("展示会", "エキスポ"),
            "locale": {"hl": "ja", "gl": "JP", "ceid": "JP:ja"},
        }

        with patch.object(update_data, "urlopen", return_value=FakeResponse(xml)):
            records = update_data.fetch_feed(feed)

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["region"], "日本")
        self.assertEqual(records[0]["tags"], ["輔具", "長照", "遠距醫療"])

    def test_country_detection_uses_keywords_then_feed_default(self):
        cases = (
            ("Care expo in Taipei", "Taiwan", "台灣"),
            ("Japan care exhibition in Tokyo", "美國", "日本"),
            ("US assistive technology expo", "其他國家", "美國"),
            ("MEDICA in Düsseldorf", "美國", "德國"),
            ("Healthcare expo in Seoul", "美國", "韓國"),
            ("Singapore health fair", "其他國家", "新加坡"),
            ("Care exhibition in Paris", "美國", "其他國家"),
            ("Unspecified care exhibition", None, "其他國家"),
        )
        for text, default_country, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(update_data.detect_country(text, default_country), expected)

    def test_update_deduplicates_and_keeps_latest_sixty(self):
        start = datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=8)))
        older_duplicate = {
            "title": "Older duplicate",
            "region": "台灣",
            "tags": ["輔具"],
            "publishedAt": start.isoformat(timespec="minutes"),
            "url": "https://example.test/same",
        }
        taiwan_only = {
            "title": "Taiwan event",
            "region": "台灣",
            "tags": ["長照"],
            "publishedAt": start.isoformat(timespec="minutes"),
            "url": "https://example.test/taiwan",
        }
        newer_duplicate = {
            **older_duplicate,
            "title": "Latest duplicate",
            "region": "日本",
            "publishedAt": (start + timedelta(days=2)).isoformat(timespec="minutes"),
        }
        worldwide = [
            {
                "title": f"Event {index}",
                "region": "美國",
                "tags": ["智慧醫療"],
                "publishedAt": (start + timedelta(days=index + 3)).isoformat(timespec="minutes"),
                "url": f"https://example.test/{index}",
            }
            for index in range(59)
        ]

        with tempfile.TemporaryDirectory() as directory:
            data_file = Path(directory) / "data.json"
            feeds = ({"name": "台灣"}, {"name": "美國/全球"})
            with (
                patch.object(update_data, "DATA_FILE", data_file),
                patch.object(update_data, "FEEDS", feeds),
                patch.object(
                    update_data,
                    "fetch_feed",
                    side_effect=[[older_duplicate, taiwan_only], [newer_duplicate, *worldwide]],
                ),
            ):
                update_data.main()

            payload = json.loads(data_file.read_text(encoding="utf-8"))

        self.assertEqual(len(payload["events"]), 60)
        self.assertEqual(payload["events"][0]["title"], "Event 58")
        duplicate = next(event for event in payload["events"] if event["url"].endswith("/same"))
        self.assertEqual(duplicate["title"], "Latest duplicate")

    def test_all_feed_failures_leave_existing_data_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            data_file = Path(directory) / "data.json"
            data_file.write_text('{"events": ["keep"]}\n', encoding="utf-8")
            feeds = ({"name": "台灣"}, {"name": "美國/全球"})
            with (
                patch.object(update_data, "DATA_FILE", data_file),
                patch.object(update_data, "FEEDS", feeds),
                patch.object(update_data, "fetch_feed", side_effect=URLError("offline")),
            ):
                with self.assertRaises(RuntimeError):
                    update_data.main()

            self.assertEqual(data_file.read_text(encoding="utf-8"), '{"events": ["keep"]}\n')


if __name__ == "__main__":
    unittest.main()
