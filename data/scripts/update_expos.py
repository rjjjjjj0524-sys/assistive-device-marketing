import json
import re
import time
from datetime import date, datetime, timezone
from difflib import SequenceMatcher
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "data" / "expos.json"

WINDOW_START = date(2026, 9, 1)
WINDOW_END = date(2027, 9, 30)
USER_AGENT = "CareScapeExpoCalendar/1.0"


class JsonLdParser(HTMLParser):
    """讀取網頁中的 application/ld+json 區塊。"""

    def __init__(self):
        super().__init__()
        self.in_jsonld = False
        self.parts = []
        self.documents = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "script":
            return

        attributes = dict(attrs)
        content_type = attributes.get("type", "").lower()

        if "ld+json" in content_type:
            self.in_jsonld = True
            self.parts = []

    def handle_data(self, data):
        if self.in_jsonld:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag.lower() != "script" or not self.in_jsonld:
            return

        text = "".join(self.parts).strip()
        if text:
            try:
                self.documents.append(json.loads(text))
            except json.JSONDecodeError:
                print("忽略無法解析的 JSON-LD 區塊")

        self.in_jsonld = False
        self.parts = []


def walk_json(value):
    """遞迴處理 JSON-LD 物件、清單與 @graph。"""
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_json(child)


def parse_date(value):
    if not isinstance(value, str) or not value.strip():
        return None

    value = value.strip()
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None


def event_types(value):
    if isinstance(value, list):
        return [str(item).lower() for item in value]
    if value:
        return [str(value).lower()]
    return []


def normalize_name(value):
    return " ".join(
        re.findall(r"[a-z0-9\u4e00-\u9fff]+", str(value).lower())
    )


def similarity(left, right):
    left_normalized = normalize_name(left)
    right_normalized = normalize_name(right)

    if not left_normalized or not right_normalized:
        return 0.0
    if left_normalized in right_normalized or right_normalized in left_normalized:
        return 1.0
    return SequenceMatcher(None, left_normalized, right_normalized).ratio()


def fetch_jsonld(url):
    request = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml"
        }
    )

    with urlopen(request, timeout=30) as response:
        html = response.read().decode("utf-8", errors="replace")

    parser = JsonLdParser()
    parser.feed(html)

    return [
        item
        for document in parser.documents
        for item in walk_json(document)
    ]


def find_official_dates(record):
    try:
        objects = fetch_jsonld(record["url"])
    except Exception as error:
        print(f"讀取失敗：{record['name']} — {error}")
        return None

    matches = []

    for item in objects:
        types = event_types(item.get("@type"))
        if not any("event" in item_type for item_type in types):
            continue

        official_name = str(item.get("name", ""))
        score = similarity(record["name"], official_name)

        start = parse_date(item.get("startDate"))
        end = parse_date(item.get("endDate")) or start

        if not start or not end:
            continue
        if start < WINDOW_START or start > WINDOW_END:
            continue
        if score < 0.45:
            continue

        matches.append((score, start, end, official_name))

    if not matches:
        print(f"沒有找到可確認日期：{record['name']}")
        return None

    matches.sort(key=lambda result: (result[0], result[1]), reverse=True)
    score, start, end, official_name = matches[0]
    print(
        f"日期讀取成功：{record['name']} "
        f"({official_name}) {start} 至 {end}"
    )
    return start.isoformat(), end.isoformat()


def main():
    if not DATA_FILE.exists():
        raise FileNotFoundError(f"找不到資料檔：{DATA_FILE}")

    payload = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    if not isinstance(payload.get("events"), list):
        raise ValueError("資料格式錯誤：expos.json 必須包含 events 陣列")

    changed = False

    for record in payload["events"]:
        if not record.get("url"):
            print(f"略過沒有來源網址的資料：{record.get('name', '未命名')}")
            continue

        dates = find_official_dates(record)

        if dates:
            start, end = dates
            if record.get("start") != start or record.get("end") != end:
                record["start"] = start
                record["end"] = end
                record["dateSource"] = record["url"]
                changed = True

        # 避免過快連續請求來源網站
        time.sleep(1)

    checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload["lastChecked"] = checked_at
    payload["updated"] = checked_at

    DATA_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )

    print(f"檢查完成：共 {len(payload['events'])} 筆展覽。")
    if changed:
        print("已更新至少一筆官方日期。")
    else:
        print("沒有讀取到需要更新的官方日期。")


if __name__ == "__main__":
    main()
