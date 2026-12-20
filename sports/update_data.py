import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

DATA_PATH = Path(__file__).parent / "data.json"

FEEDS = [
    {"name": "Pressaris", "url": "https://www.pressaris.gr/feed/", "filter_aris": False},
    {"name": "AllAboutAris", "url": "https://www.allaboutaris.gr/feed/", "filter_aris": False},
    {"name": "Sport24", "url": "https://www.sport24.gr/rss", "filter_aris": True},
    {"name": "Gazzetta", "url": "https://www.gazzetta.gr/rss", "filter_aris": True},
    {"name": "Metrosport", "url": "https://www.metrosport.gr/rss", "filter_aris": True},
    {"name": "SDNA", "url": "https://www.sdna.gr/rss", "filter_aris": True},
    {"name": "Contra", "url": "https://www.contra.gr/rss", "filter_aris": True},
    {"name": "NovaSports", "url": "https://www.novasports.gr/feed/", "filter_aris": True},
    {"name": "ERT Sports", "url": "https://www.ertsports.gr/feed/", "filter_aris": True},
]

ARIS_KEYWORDS = ("αρης", "άρης", "αρη ", "άρη ", "aris", "αρεια", "βικελίδης", "βικελιδης", "αλεξάνδρειο", "αλεξανδρειο", "καε αρης", "παε αρης")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; ArisPortalBot/2.0)"}


def clean_html(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_date(raw: str) -> float:
    if not raw:
        return 0.0
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return 0.0


def fetch_feed(feed: dict) -> list[dict]:
    items = []
    req = urllib.request.Request(feed["url"], headers=HEADERS)
    with urllib.request.urlopen(req, timeout=12) as resp:
        raw = resp.read()
    root = ET.fromstring(raw)

    # Support both RSS (<item>) and Atom (<entry>)
    entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    for entry in entries[:25]:
        title = entry.findtext("title") or entry.findtext("{http://www.w3.org/2005/Atom}title") or ""
        link = entry.findtext("link") or ""
        if not link:
            link_el = entry.find("{http://www.w3.org/2005/Atom}link")
            if link_el is not None:
                link = link_el.attrib.get("href", "")
        pub_raw = (
            entry.findtext("pubDate")
            or entry.findtext("updated")
            or entry.findtext("{http://www.w3.org/2005/Atom}updated")
            or entry.findtext("{http://www.w3.org/2005/Atom}published")
            or ""
        )
        title = clean_html(title)
        link = link.strip()
        if not title or not link:
            continue

        if feed["filter_aris"]:
            haystack = title.lower()
            if not any(k in haystack for k in ARIS_KEYWORDS):
                continue

        ts = parse_date(pub_raw)
        iso_date = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat() if ts > 0 else ""
        items.append({
            "source": feed["name"],
            "title": title,
            "url": link,
            "published_at": iso_date,
            "ts": ts,
        })
    return items


def main():
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    collected = []
    seen_titles = set()

    for feed in FEEDS:
        try:
            for item in fetch_feed(feed):
                norm = re.sub(r"[^a-zα-ω0-9]", "", item["title"].lower())
                if norm in seen_titles:
                    continue
                seen_titles.add(norm)
                collected.append(item)
        except Exception as exc:
            print(f"[WARN] {feed['name']} failed: {exc}")

    # Sort strictly newest-first
    collected.sort(key=lambda x: x["ts"], reverse=True)
    for item in collected:
        item.pop("ts", None)

    if collected:
        data["news"] = collected[:40]
    data["updated_at"] = datetime.now(timezone.utc).isoformat()

    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Saved {len(data['news'])} news items.")


if __name__ == "__main__":
    main()
