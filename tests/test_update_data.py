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
            <title>Assistive technology exhibition 2027 announced</title>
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
            "region": "worldwide",
            "query_terms": ("exhibition",),
            "locale": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
        }

        with patch.object(update_data, "urlopen", return_value=FakeResponse(xml)):
            records = update_data.fetch_feed(feed)

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["region"], "worldwide")
        self.assertEqual(records[0]["tags"], ["輔具", "長照"])
        self.assertEqual(records[0]["publishedAt"], "2025-12-13T08:00+08:00")

    def test_update_deduplicates_and_keeps_latest_sixty(self):
        start = datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=8)))
        older_duplicate = {
            "title": "Older duplicate",
            "region": "taiwan",
            "tags": ["輔具"],
            "publishedAt": start.isoformat(timespec="minutes"),
            "url": "https://example.test/same",
        }
        taiwan_only = {
            "title": "Taiwan event",
            "region": "taiwan",
            "tags": ["長照"],
            "publishedAt": start.isoformat(timespec="minutes"),
            "url": "https://example.test/taiwan",
        }
        newer_duplicate = {
            **older_duplicate,
            "title": "Latest duplicate",
            "region": "worldwide",
            "publishedAt": (start + timedelta(days=2)).isoformat(timespec="minutes"),
        }
        worldwide = [
            {
                "title": f"Event {index}",
                "region": "worldwide",
                "tags": ["智慧醫療"],
                "publishedAt": (start + timedelta(days=index + 3)).isoformat(timespec="minutes"),
                "url": f"https://example.test/{index}",
            }
            for index in range(59)
        ]

        with tempfile.TemporaryDirectory() as directory:
            data_file = Path(directory) / "data.json"
            feeds = ({"region": "taiwan"}, {"region": "worldwide"})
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
            feeds = ({"region": "taiwan"}, {"region": "worldwide"})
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
