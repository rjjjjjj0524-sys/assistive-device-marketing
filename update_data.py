#!/usr/bin/env python3
"""Fetch topic-matched exhibition announcements from Google News RSS."""

import json
import re
import sys
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data.json"
TAIPEI = timezone(timedelta(hours=8))
USER_AGENT = "CareScapeExhibitionNotice/1.0"
LIMIT = 60

TOPICS = {
    "輔具": ("輔具", "assistive technology", "rehabilitation"),
    "長照": ("長照", "長期照護", "長期照顧", "long-term care", "elderly care"),
    "遠距醫療": ("遠距醫療", "telemedicine", "telehealth"),
    "智慧醫療": ("智慧醫療", "smart healthcare", "digital health"),
}
FEEDS = (
    {
        "region": "taiwan",
        "query_terms": (
            "展覽", "博覽會", "醫療展", "醫療科技展", "exhibition", "expo",
        ),
        "locale": {"hl": "zh-TW", "gl": "TW", "ceid": "TW:zh-Hant"},
    },
    {
        "region": "worldwide",
        "query_terms": (
            "exhibition", "medical exhibition", "expo", "healthcare expo",
            "medical fair", "trade fair", "展覽", "博覽會",
        ),
        "locale": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
    },
)


def clean_text(value):
    value = unescape(value or "")
    return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", value)).strip()


def parse_published(value):
    if not value:
        return None
    try:
        published = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        try:
            published = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    return published.astimezone(TAIPEI)


def matched_topics(text):
    searchable = text.casefold()
    return [
        topic
        for topic, keywords in TOPICS.items()
        if any(keyword.casefold() in searchable for keyword in keywords)
    ]


def fetch_feed(feed):
    query = (
        f'({" OR ".join(feed["query_terms"])}) '
        f'({" OR ".join(keyword for keywords in TOPICS.values() for keyword in keywords)})'
    )
    url = "https://news.google.com/rss/search?" + urlencode(
        {"q": query, **feed["locale"]}
    )
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=30) as response:
        xml_data = response.read()

    root = ET.fromstring(xml_data)
    records = []
    for item in root.findall(".//item"):
        title = clean_text(item.findtext("title"))
        summary = clean_text(item.findtext("description"))
        topics = matched_topics(f"{title} {summary}")
        if not title or not topics:
            continue

        link = (item.findtext("link") or "").strip()
        if not link:
            continue
        published = parse_published(item.findtext("pubDate"))
        records.append({
            "title": title,
            "region": feed["region"],
            "tags": topics,
            "publishedAt": published.isoformat(timespec="minutes") if published else None,
            "url": link,
        })
    return records


def main():
    all_records = []
    succeeded = 0
    for feed in FEEDS:
        try:
            records = fetch_feed(feed)
        except (URLError, TimeoutError, ET.ParseError, OSError) as error:
            print(f"無法讀取 {feed['region']} Google News RSS：{error}", file=sys.stderr)
            continue
        succeeded += 1
        all_records.extend(records)

    if succeeded == 0:
        raise RuntimeError("所有 Google News RSS 資料來源皆無法讀取；保留既有 data.json。")

    def sort_key(record):
        published = parse_published(record["publishedAt"]) if record["publishedAt"] else None
        return published or datetime.min.replace(tzinfo=TAIPEI)

    unique = {}
    for record in all_records:
        key = record["url"].split("#", 1)[0]
        existing = unique.get(key)
        if existing is None or sort_key(record) > sort_key(existing):
            unique[key] = record

    events = sorted(unique.values(), key=sort_key, reverse=True)[:LIMIT]
    payload = {
        "updatedAt": datetime.now(TAIPEI).isoformat(timespec="seconds"),
        "events": events,
    }
    DATA_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"更新完成：{len(events)} 則公告，最後更新時間 {payload['updatedAt']}。")


if __name__ == "__main__":
    main()
