"""Scrape Boson AI blog from the server-rendered listing page."""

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
ORG_KEY = "boson"
BASE_URL = "https://www.boson.ai"


def parse_date(date_str):
    if not date_str:
        return None
    for fmt in (
        "%Y-%m-%d", "%d %B %Y", "%d %b %Y",
        "%b. %d, %Y", "%B %d, %Y", "%b %d, %Y",
    ):
        try:
            return datetime.strptime(date_str.strip(), fmt).replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue
    return None


def extract(html):
    soup = BeautifulSoup(html, "html.parser")
    posts = []
    seen = set()
    for a in soup.select('a[href^="/blog/"]'):
        time_el = a.find("time")
        if not time_el:
            continue
        href = a.get("href", "")
        if not href or href in seen:
            continue
        title_el = a.select_one('[class*="title"]') or a.find(["h1", "h2", "h3"])
        title = title_el.get_text(" ", strip=True) if title_el else ""
        if not title:
            continue
        seen.add(href)
        slug = href.rstrip("/").split("/")[-1]
        date_str = time_el.get("datetime") or time_el.get_text(strip=True)
        pub = parse_date(date_str) or datetime.now(timezone.utc).isoformat()
        item_id = hashlib.md5(f"boson_blog_{slug}".encode()).hexdigest()
        posts.append(compact({
            "id": item_id, "source": "boson", "type": "blog",
            "title": title, "url": f"{BASE_URL}{href}",
            "published_date": pub, "organization": "Boson AI",
        }))
    return posts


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
