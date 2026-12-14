#!/usr/bin/env python3
"""Refresh a curated directory of care exhibitions from their official websites."""

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data.json"
TAIPEI = timezone(timedelta(hours=8))
USER_AGENT = "CareScapeOfficialExhibitions/1.0 (+https://github.com/)"
UNKNOWN_DATE = "依官網最新公告"

TOPIC_KEYWORDS = {
    "輔具": (
        "輔具", "assistive technology", "rehabilitation", "福祉用具",
        "福祉機器", "リハビリ",
    ),
    "長照": (
        "長照", "長期照護", "長期照顧", "long-term care", "elderly care",
        "介護", "高齢者ケア",
    ),
    "遠距醫療": (
        "遠距醫療", "telemedicine", "telehealth", "遠隔医療", "オンライン診療",
    ),
    "智慧醫療": (
        "智慧醫療", "smart healthcare", "digital health",
        "スマート医療", "スマートヘルスケア",
    ),
}

# These are event organizer domains, not news or search-result pages.
OFFICIAL_EXHIBITIONS = (
    {
        "title": "ATLife 臺灣輔具暨長期照護大展",
        "country": "台灣",
        "city": "台北",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "長照"],
        "link": "https://www.chanchao.com.tw/ATLife/",
    },
    {
        "title": "台北國際照顧博覽會 Cares Expo Taipei",
        "country": "台灣",
        "city": "台北",
        "event_date": UNKNOWN_DATE,
        "tags": ["長照", "智慧醫療"],
        "link": "https://www.caresexpo.com/",
    },
    {
        "title": "台灣醫療科技展 Healthcare+ Expo Taiwan",
        "country": "台灣",
        "city": "台北",
        "event_date": UNKNOWN_DATE,
        "tags": ["遠距醫療", "智慧醫療"],
        "link": "https://expo.taiwan-healthcare.org/",
    },
    {
        "title": "台灣國際醫療暨健康照護展 Medical Taiwan",
        "country": "台灣",
        "city": "台北",
        "event_date": UNKNOWN_DATE,
        "tags": ["長照", "智慧醫療"],
        "link": "https://www.medicaltaiwan.com.tw/",
    },
    {
        "title": "東京國際福祉機器展 H.C.R.",
        "country": "日本",
        "city": "東京",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "長照"],
        "link": "https://www.hcr.or.jp/",
    },
    {
        "title": "日本國際介護與護理展 CareTEX",
        "country": "日本",
        "city": "東京",
        "event_date": UNKNOWN_DATE,
        "tags": ["長照", "輔具"],
        "link": "https://caretex.jp/",
    },
    {
        "title": "日本醫療展 Medical Japan",
        "country": "日本",
        "city": "大阪",
        "event_date": UNKNOWN_DATE,
        "tags": ["智慧醫療", "遠距醫療"],
        "link": "https://www.medical-jpn.jp/",
    },
    {
        "title": "杜塞道夫國際輔具與復健展 REHACARE",
        "country": "德國",
        "city": "杜塞道夫",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "長照"],
        "link": "https://www.rehacare.com/",
    },
    {
        "title": "杜塞道夫國際醫療器材展 MEDICA",
        "country": "德國",
        "city": "杜塞道夫",
        "event_date": UNKNOWN_DATE,
        "tags": ["智慧醫療", "遠距醫療"],
        "link": "https://www.medica-tradefair.com/",
    },
    {
        "title": "HIMSS 全球健康與醫療資訊大會",
        "country": "美國",
        "city": "拉斯維加斯",
        "event_date": UNKNOWN_DATE,
        "tags": ["智慧醫療", "遠距醫療"],
        "link": "https://www.himssconference.com/",
    },
    {
        "title": "美國復健與輔具展 Abilities Expo",
        "country": "美國",
        "city": "城市依官網公告",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "長照"],
        "link": "https://www.abilities.com/",
    },
    {
        "title": "韓國國際醫療器材暨醫院設備展 KIMES",
        "country": "韓國",
        "city": "首爾",
        "event_date": UNKNOWN_DATE,
        "tags": ["智慧醫療", "遠距醫療"],
        "link": "https://www.kimes.kr/",
    },
    {
        "title": "新加坡國際醫療展 Medical Fair Asia",
        "country": "新加坡",
        "city": "新加坡",
        "event_date": UNKNOWN_DATE,
        "tags": ["智慧醫療", "輔具"],
        "link": "https://www.medicalfair-asia.com/",
    },
    {
        "title": "杜拜阿拉伯國際醫療設備展 Arab Health",
        "country": "阿聯酋 (杜拜)",
        "city": "杜拜",
        "event_date": UNKNOWN_DATE,
        "tags": ["智慧醫療", "遠距醫療"],
        "link": "https://arabhealthonline.com/",
    },
    {
        "title": "Naidex 英國國際輔具與無障礙展",
        "country": "英國",
        "city": "伯明罕",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "長照"],
        "link": "https://www.naidex.co.uk/",
    },
    {
        "title": "Digital Healthcare Show",
        "country": "英國",
        "city": "倫敦",
        "event_date": UNKNOWN_DATE,
        "tags": ["遠距醫療", "智慧醫療"],
        "link": "https://digitalhealthcareshow.com/",
    },
    {
        "title": "HLTH Europe",
        "country": "荷蘭",
        "city": "阿姆斯特丹",
        "event_date": UNKNOWN_DATE,
        "tags": ["遠距醫療", "智慧醫療"],
        "link": "https://europe.hlth.com/",
    },
    {
        "title": "Zorg & ICT 荷蘭醫療照護展",
        "country": "荷蘭",
        "city": "烏特勒支",
        "event_date": UNKNOWN_DATE,
        "tags": ["遠距醫療", "智慧醫療"],
        "link": "https://www.zorg-en-ict.nl/",
    },
    {
        "title": "Swiss Medtech Expo",
        "country": "瑞士",
        "city": "琉森",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "智慧醫療"],
        "link": "https://www.medtech-expo.ch/",
    },
    {
        "title": "SantExpo 法國國際醫療照護展",
        "country": "法國",
        "city": "巴黎",
        "event_date": UNKNOWN_DATE,
        "tags": ["長照", "智慧醫療"],
        "link": "https://www.santexpo.com/",
    },
    {
        "title": "Global Expo on Health, Social Care & Assistive Technology",
        "country": "愛爾蘭",
        "city": "依官網公告",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "長照"],
        "link": "https://globalhealthexpo2027.org/",
    },
    {
        "title": "Zero Project Conference",
        "country": "奧地利",
        "city": "維也納",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "長照"],
        "link": "https://zeroproject.org/",
    },
    {
        "title": "AAATE 歐洲輔具技術年會",
        "country": "比利時",
        "city": "依官網公告",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具"],
        "link": "https://aaate.net/",
    },
    {
        "title": "Medical Fair Thailand",
        "country": "泰國",
        "city": "曼谷",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "智慧醫療"],
        "link": "https://www.medicalfair-thailand.com/",
    },
    {
        "title": "Medical Fair India",
        "country": "印度",
        "city": "孟買",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "智慧醫療"],
        "link": "https://www.medicalfair-india.com/",
    },
    {
        "title": "ATSA Independent Living Expo",
        "country": "澳洲",
        "city": "依官網公告",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "長照"],
        "link": "https://www.atsa.org.au/",
    },
    {
        "title": "Canadian Disability Tech Summit",
        "country": "加拿大",
        "city": "依官網公告",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "智慧醫療"],
        "link": "https://disabilitytechsummit.ca/",
    },
    {
        "title": "Hospitalar 巴西國際醫療與復健展",
        "country": "巴西",
        "city": "聖保羅",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "智慧醫療"],
        "link": "https://www.hospitalar.com/",
    },
    {
        "title": "Global Health Exhibition Saudi Arabia",
        "country": "沙烏地阿拉伯",
        "city": "利雅德",
        "event_date": UNKNOWN_DATE,
        "tags": ["智慧醫療", "遠距醫療"],
        "link": "https://www.globalhealthsaudi.com/",
    },
    {
        "title": "Care & Rehabilitation Expo China",
        "country": "中國",
        "city": "北京",
        "event_date": UNKNOWN_DATE,
        "tags": ["輔具", "長照"],
        "link": "https://www.crexpo.cn/en",
    },
)

SOURCE_BATCHES = {
    "歐洲": ("英國", "荷蘭", "瑞士", "法國", "愛爾蘭", "奧地利", "比利時", "德國"),
    "東南亞與紐澳": ("泰國", "印度", "澳洲", "新加坡", "韓國", "日本", "台灣", "中國"),
    "美洲與中東": ("加拿大", "巴西", "美國", "沙烏地阿拉伯", "阿聯酋 (杜拜)"),
}


class OfficialPageParser(HTMLParser):
    """Collect official-site text, metadata, and JSON-LD event documents."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text_parts = []
        self.metadata = {}
        self.jsonld_parts = []
        self._in_jsonld = False
        self._current_jsonld = []

    def handle_starttag(self, tag, attrs):
        attributes = {key.lower(): value or "" for key, value in attrs}
        if tag.lower() == "meta":
            key = (
                attributes.get("property")
                or attributes.get("name")
                or attributes.get("itemprop")
                or ""
            ).lower()
            content = attributes.get("content", "").strip()
            if key and content:
                self.metadata[key] = content
        elif tag.lower() == "script" and "ld+json" in attributes.get("type", "").lower():
            self._in_jsonld = True
            self._current_jsonld = []

    def handle_data(self, data):
        if self._in_jsonld:
            self._current_jsonld.append(data)
        else:
            self.text_parts.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self._in_jsonld:
            self.jsonld_parts.append("".join(self._current_jsonld))
            self._current_jsonld = []
            self._in_jsonld = False


def walk_json(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_json(child)


def is_event_type(value):
    values = value if isinstance(value, list) else [value]
    return any("event" in str(item).casefold() for item in values)


def parse_iso_date(value):
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def collect_structured_events(parser):
    events = []
    for source in parser.jsonld_parts:
        try:
            document = json.loads(source)
        except json.JSONDecodeError:
            continue
        events.extend(item for item in walk_json(document) if is_event_type(item.get("@type")))
    return events


def event_date_from_structured_data(parser):
    candidates = []
    for item in collect_structured_events(parser):
        start = parse_iso_date(item.get("startDate"))
        end = parse_iso_date(item.get("endDate")) or start
        if start:
            candidates.append((start, end, item))

    if not candidates:
        return None, None

    today = datetime.now(TAIPEI).date()
    upcoming = [candidate for candidate in candidates if candidate[1] and candidate[1] >= today]
    start, end, _ = min(upcoming, key=lambda value: value[0]) if upcoming else max(
        candidates, key=lambda value: value[0]
    )
    return start, end


COUNTRY_NAMES = {
    "taiwan": "台灣",
    "japan": "日本",
    "germany": "德國",
    "united states": "美國",
    "usa": "美國",
    "us": "美國",
    "south korea": "韓國",
    "korea": "韓國",
    "kr": "韓國",
    "singapore": "新加坡",
    "sg": "新加坡",
    "united arab emirates": "阿聯酋 (杜拜)",
    "uae": "阿聯酋 (杜拜)",
    "ae": "阿聯酋 (杜拜)",
    "tw": "台灣",
    "jp": "日本",
    "de": "德國",
    "united kingdom": "英國",
    "uk": "英國",
    "great britain": "英國",
    "netherlands": "荷蘭",
    "switzerland": "瑞士",
    "france": "法國",
    "ireland": "愛爾蘭",
    "austria": "奧地利",
    "belgium": "比利時",
    "thailand": "泰國",
    "india": "印度",
    "australia": "澳洲",
    "canada": "加拿大",
    "brazil": "巴西",
    "saudi arabia": "沙烏地阿拉伯",
    "china": "中國",
}

COUNTRY_KEYWORDS = (
    ("阿聯酋 (杜拜)", (
        "Dubai", "杜拜", "UAE", "阿聯酋", "United Arab Emirates", "Arab Health",
        "WHX Dubai",
    )),
    ("台灣", ("Taiwan", "台灣", "臺灣", "Taipei", "台北")),
    ("日本", ("Japan", "日本", "Tokyo", "東京", "Osaka", "大阪")),
    ("德國", ("Germany", "German", "德國", "Düsseldorf", "Dusseldorf", "杜塞道夫", "MEDICA")),
    ("美國", ("United States", "USA", "America", "美國", "Las Vegas", "CES")),
    ("韓國", ("South Korea", "Korea", "韓國", "首爾", "Seoul", "KIMES")),
    ("新加坡", ("Singapore", "新加坡")),
    ("英國", ("United Kingdom", "Great Britain", "英國", "London", "Naidex")),
    ("荷蘭", ("Netherlands", "荷蘭", "Amsterdam", "Utrecht")),
    ("瑞士", ("Switzerland", "瑞士", "Zurich", "Lucerne")),
    ("法國", ("France", "法國", "Paris", "SantExpo")),
    ("愛爾蘭", ("Ireland", "愛爾蘭", "Dublin")),
    ("奧地利", ("Austria", "奧地利", "Vienna")),
    ("比利時", ("Belgium", "比利時", "Brussels")),
    ("泰國", ("Thailand", "泰國", "Bangkok")),
    ("印度", ("India", "印度", "Mumbai")),
    ("澳洲", ("Australia", "澳洲", "Sydney", "Melbourne")),
    ("加拿大", ("Canada", "加拿大", "Toronto")),
    ("巴西", ("Brazil", "巴西", "São Paulo", "Sao Paulo")),
    ("沙烏地阿拉伯", ("Saudi Arabia", "沙烏地阿拉伯", "Riyadh")),
    ("中國", ("China", "中國", "Beijing", "北京")),
)


def detect_country(text, default_country):
    normalized_text = str(text or "").casefold()
    for country, keywords in COUNTRY_KEYWORDS:
        if any(keyword.casefold() in normalized_text for keyword in keywords):
            return country
    return default_country or "其他國家"


def structured_location(parser):
    for item in collect_structured_events(parser):
        location = item.get("location")
        locations = location if isinstance(location, list) else [location]
        for place in locations:
            if not isinstance(place, dict):
                continue
            address = place.get("address", {})
            if not isinstance(address, dict):
                address = {}
            city = address.get("addressLocality") or address.get("addressRegion")
            country = address.get("addressCountry")
            if isinstance(country, dict):
                country = country.get("name")
            normalized_country = COUNTRY_NAMES.get(str(country or "").casefold())
            if normalized_country == "阿聯酋 (杜拜)" or str(city or "").casefold() in {
                "dubai", "دبي"
            }:
                normalized_country = "阿聯酋 (杜拜)"
            if city or normalized_country:
                return normalized_country, city
    return None, None


def event_date_from_metadata(parser):
    for key in ("eventstartdate", "startdate", "start_date"):
        start = parse_iso_date(parser.metadata.get(key))
        if not start:
            continue
        end = None
        for end_key in ("eventenddate", "enddate", "end_date"):
            end = parse_iso_date(parser.metadata.get(end_key))
            if end:
                break
        return start, end or start
    return None, None


def event_date_from_text(text):
    east_asian_range = re.compile(
        r"(?P<year>20\d{2})年\s*(?P<month>\d{1,2})月\s*(?P<day>\d{1,2})日\s*"
        r"(?:[～〜~\-–—]|から|至|到)\s*"
        r"(?:(?P<endyear>20\d{2})年\s*)?"
        r"(?:(?P<endmonth>\d{1,2})月\s*)?(?P<endday>\d{1,2})日"
    )
    match = east_asian_range.search(text)
    if match:
        groups = match.groupdict()
        year = int(groups["endyear"] or groups["year"])
        month = int(groups["endmonth"] or groups["month"])
        try:
            start = date(int(groups["year"]), int(groups["month"]), int(groups["day"]))
            end = date(year, month, int(groups["endday"]))
        except ValueError:
            pass
        else:
            if end >= start:
                return start, end

    patterns = (
        re.compile(
            r"(?P<start>20\d{2}-\d{2}-\d{2})\s*(?:to|through|[-–—~])\s*"
            r"(?P<end>20\d{2}-\d{2}-\d{2})",
            re.IGNORECASE,
        ),
        re.compile(
            r"(?P<month>January|February|March|April|May|June|July|August|September|"
            r"October|November|December)\s+(?P<day>\d{1,2})\s*(?:[-–—~]|to)\s*"
            r"(?P<endday>\d{1,2}),?\s+(?P<year>20\d{2})",
            re.IGNORECASE,
        ),
        re.compile(
            r"(?P<day>\d{1,2})\s*(?:[-–—~]|to)\s*(?P<endday>\d{1,2})\s+"
            r"(?P<month>January|February|March|April|May|June|July|August|September|"
            r"October|November|December)\s+(?P<year>20\d{2})",
            re.IGNORECASE,
        ),
    )
    for pattern in patterns:
        match = pattern.search(text)
        if not match:
            continue
        groups = match.groupdict()
        if groups.get("start"):
            start = parse_iso_date(groups["start"])
            end = parse_iso_date(groups["end"])
        else:
            month = groups["month"]
            year = int(groups["year"])
            start_day = groups.get("day")
            end_day = groups.get("endday")
            try:
                if start_day is None:
                    continue
                start = datetime.strptime(
                    f"{month} {start_day} {year}", "%B %d %Y"
                ).date()
                end = datetime.strptime(
                    f"{month} {end_day} {year}", "%B %d %Y"
                ).date()
            except ValueError:
                continue
        if start and end and end >= start:
            return start, end
    return None, None


def format_event_date(start, end):
    if not start:
        return UNKNOWN_DATE
    if not end or start == end:
        return start.isoformat()
    return f"{start.isoformat()} ~ {end.isoformat()}"


def matching_topics(text):
    searchable = text.casefold()
    return [
        topic
        for topic, keywords in TOPIC_KEYWORDS.items()
        if any(keyword.casefold() in searchable for keyword in keywords)
    ]


def event_page_date(parser):
    start, end = event_date_from_structured_data(parser)
    if not start:
        start, end = event_date_from_metadata(parser)
    if not start:
        start, end = event_date_from_text(" ".join(parser.text_parts))
    return format_event_date(start, end)


def official_topic_text(parser):
    values = [
        parser.metadata.get("description", ""),
        parser.metadata.get("og:description", ""),
        parser.metadata.get("twitter:description", ""),
    ]
    for item in collect_structured_events(parser):
        values.extend((str(item.get("name", "")), str(item.get("description", ""))))
    return " ".join(values)


def fetch_official_page(event):
    request = Request(
        event["link"],
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    with urlopen(request, timeout=25) as response:
        html = response.read().decode("utf-8", errors="replace")

    parser = OfficialPageParser()
    parser.feed(html)
    matched = matching_topics(f"{event['title']} {official_topic_text(parser)}")
    event_date = event_page_date(parser)
    country, city = structured_location(parser)
    country = country or detect_country(
        f"{event['title']} {event['city']} {event['link']}",
        event["country"],
    )

    # Keep the curated official name and source URL; use the official site's
    # content to confirm topics and refresh dates, never news/search results.
    return {
        **event,
        "country": country,
        "city": city or event["city"],
        "event_date": event_date,
        "tags": matched or event["tags"],
        "website_status": "可連線",
    }


def refresh_event(event):
    try:
        return fetch_official_page(event)
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeError) as error:
        print(f"官網暫時無法更新：{event['title']} — {error}", file=sys.stderr)
        return {**event, "website_status": "暫時無法確認"}


def refresh_batch(events):
    with ThreadPoolExecutor(max_workers=6) as executor:
        return list(executor.map(refresh_event, events))


def batched_exhibitions():
    known_countries = {country for countries in SOURCE_BATCHES.values() for country in countries}
    for batch_name, countries in SOURCE_BATCHES.items():
        country_set = set(countries)
        events = [
            event for event in OFFICIAL_EXHIBITIONS
            if event["country"] in country_set
        ]
        if events:
            print(f"檢查{batch_name}官方網站：{len(events)} 個")
            yield from refresh_batch(events)

    unbatched = [
        event for event in OFFICIAL_EXHIBITIONS
        if event["country"] not in known_countries
    ]
    if unbatched:
        print(f"檢查其他國家官方網站：{len(unbatched)} 個")
        yield from refresh_batch(unbatched)


def main():
    events = list(batched_exhibitions())
    payload = {
        "updatedAt": datetime.now(TAIPEI).isoformat(timespec="seconds"),
        "events": events,
    }
    DATA_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"已檢查 {len(events)} 個官方展覽網站，更新時間 {payload['updatedAt']}。")


if __name__ == "__main__":
    main()
