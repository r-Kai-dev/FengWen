"""Scrape Sesame AI blog from __NEXT_DATA__ JSON."""

import hashlib
import logging
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from utils import (
    FEEDS_DIR, setup_logging, ensure_output_dir,
    load_feeds_config, fetch_page, compact, write_atom_feed,
)

setup_logging()
ensure_output_dir()
ORG_KEY = "sesame"
BASE_URL = "https://www.sesame.com"


def extract(html):
    soup = BeautifulSoup(html, "html.parser")
    entries = []
    seen = set()
    for link in soup.select('a[href^="/journal/"]'):
        href = link.get("href", "")
        title = link.get_text(strip=True)
        if not href or not title or href in seen:
            continue
        card = link
        time_el = None
        for _ in range(5):
            card = card.parent
            if not card:
                break
            time_el = card.find("time")
            if time_el:
                break
        if not time_el:
            continue
        seen.add(href)
        summary_el = card.find("p")
        summary = summary_el.get_text(strip=True) if summary_el else None
        date_str = time_el.get("datetime", "") or time_el.get_text(strip=True)
        pub = None
        for fmt in ("%Y-%m-%d", "%B %d, %Y"):
            try:
                pub = datetime.strptime(date_str, fmt).replace(tzinfo=timezone.utc).isoformat()
                break
            except ValueError:
                continue
        slug = href.rstrip("/").split("/")[-1]
        item_id = hashlib.md5(f"sesame_blog_{slug}".encode()).hexdigest()
        entries.append(compact({
            "id": item_id, "source": "sesame", "type": "blog",
            "title": title, "url": f"{BASE_URL}{href}", "summary": summary,
            "published_date": pub, "organization": "Sesame",
        }))
    return entries


def main():
    config = load_feeds_config(ORG_KEY)
    page = config["pages"]["blog"]
    logging.info("Fetching %s: %s", page["label"], page["url"])
    html = fetch_page(page["url"], impersonate="chrome131")
    entries = extract(html)
    if not entries:
        logging.warning("No entries found")
        return
    entries.sort(key=lambda x: x.get("published_date", ""), reverse=True)
    write_atom_feed(FEEDS_DIR / page["output_file"], entries,
                    feed_title=page["label"], feed_link=page["url"],
                    feed_icon=config.get("favicon"))

if __name__ == "__main__":
    main()
