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
    "輔具": (
        "輔具", "assistive technology", "rehabilitation",
        "福祉用具", "福祉機器", "リハビリ",
    ),
    "長照": (
        "長照", "長期照護", "長期照顧", "long-term care", "elderly care",
        "介護", "高齢者ケア",
    ),
    "遠距醫療": ("遠距醫療", "telemedicine", "telehealth", "遠隔医療", "オンライン診療"),
    "智慧醫療": (
        "智慧醫療", "smart healthcare", "digital health",
        "スマート医療", "スマートヘルスケア",
    ),
}
EXHIBITION_TERMS = (
    "展覽", "博覽會", "展示会", "エキスポ", "expo", "exhibition", "fair", "summit",
)
FEEDS = (
    {
        "name": "台灣",
        "default_country": "台灣",
        "query_terms": ("展覽", "博覽會", "醫療展", "醫療科技展", "exhibition", "expo"),
        "locale": {"hl": "zh-TW", "gl": "TW", "ceid": "TW:zh-Hant"},
    },
    {
        "name": "美國/全球",
        "default_country": "其他國家",
        "query_terms": (
            "exhibition", "medical exhibition", "expo", "healthcare expo",
            "medical fair", "trade fair", "summit", "展覽", "博覽會",
        ),
        "locale": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
    },
    {
        "name": "日本",
        "default_country": "日本",
        "query_terms": ("展示会", "エキスポ"),
        "locale": {"hl": "ja", "gl": "JP", "ceid": "JP:ja"},
    },
    {
        "name": "德國/歐洲",
        "default_country": "德國",
        "query_terms": ("MEDICA", "REHACARE", "exhibition", "expo", "fair", "summit"),
        "locale": {"hl": "en", "gl": "DE", "ceid": "DE:en"},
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


def contains_keyword(text, keyword):
    keyword = keyword.casefold()
    if keyword.isascii():
        pattern = r"(?<![a-z0-9])" + re.escape(keyword).replace(r"\ ", r"\s+") + r"(?![a-z0-9])"
        return re.search(pattern, text.casefold()) is not None
    return keyword in text.casefold()


COUNTRY_KEYWORDS = (
    ("台灣", ("台灣", "臺灣", "台北", "臺北", "高雄", "Taiwan", "Taipei", "Kaohsiung")),
    ("日本", ("日本", "東京", "大阪", "Japan", "Japanese", "Tokyo", "Osaka")),
    ("美國", ("美國", "USA", "U.S.", "US", "America", "American", "United States", "Las Vegas", "CES")),
    ("德國", ("德國", "杜塞道夫", "Germany", "German", "Dusseldorf", "Düsseldorf", "MEDICA")),
    ("韓國", ("韓國", "南韓", "首爾", "Korea", "Korean", "South Korea", "Seoul")),
    ("新加坡", ("新加坡", "Singapore", "Singaporean")),
)
OTHER_COUNTRY_KEYWORDS = (
    "法國", "France", "Paris", "英國", "United Kingdom", "Britain", "UK", "London",
    "中國", "China", "Beijing", "香港", "Hong Kong", "澳洲", "Australia", "Sydney",
    "泰國", "Thailand", "Bangkok", "馬來西亞", "Malaysia", "Kuala Lumpur",
    "荷蘭", "Netherlands", "Amsterdam", "Utrecht", "瑞士", "Switzerland", "Zurich",
    "俄羅斯", "Russia", "Moscow", "阿聯酋", "UAE", "Dubai", "Canada", "India",
    "Brazil", "Italy", "Spain",
)


def detect_country(text, default_country):
    for country, keywords in COUNTRY_KEYWORDS:
        if any(contains_keyword(text, keyword) for keyword in keywords):
            return country
    if any(contains_keyword(text, keyword) for keyword in OTHER_COUNTRY_KEYWORDS):
        return "其他國家"
    return default_country or "其他國家"


def fetch_feed(feed):
    topic_terms = tuple(keyword for keywords in TOPICS.values() for keyword in keywords)
    query = "({}) ({}) ({})".format(
        " OR ".join(feed["query_terms"]),
        " OR ".join(topic_terms),
        " OR ".join(EXHIBITION_TERMS),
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
        searchable = f"{title} {summary}"
        topics = matched_topics(searchable)
        if not title or not topics:
            continue
        if not any(contains_keyword(searchable, term) for term in EXHIBITION_TERMS):
            continue

        link = (item.findtext("link") or "").strip()
        if not link:
            continue
        published = parse_published(item.findtext("pubDate"))
        records.append({
            "title": title,
            "region": detect_country(searchable, feed.get("default_country")),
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
            source_name = feed.get("name", feed.get("region", "unknown"))
            print(f"無法讀取 {source_name} Google News RSS：{error}", file=sys.stderr)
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
