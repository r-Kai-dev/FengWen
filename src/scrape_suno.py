"""Scrape Suno blog from Next.js RSC payload."""

import hashlib
import logging
import re
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from utils import (
    FEEDS_DIR, setup_logging, ensure_output_dir,
    load_feeds_config, fetch_page, compact, write_atom_feed,
)

setup_logging()
ensure_output_dir()
ORG_KEY = "suno"
BASE_URL = "https://suno.com"


def extract(html):
    soup = BeautifulSoup(html, "html.parser")
    entries = []
    seen = set()
    for article in soup.find_all("article"):
        link = article.find("a", href=re.compile(r"^/blog/[^/]+$"))
        title_el = article.find(["h1", "h2", "h3"])
        time_el = article.find("time")
        if not link or not title_el or not time_el:
            continue
        href = link.get("href", "")
        slug = href.split("/blog/", 1)[1].strip("/")
        if not slug or slug in seen:
            continue
        title = title_el.get_text(strip=True)
        if not title:
            continue
        seen.add(slug)
        category_el = article.find("a", href=re.compile(r"^/blog/category/"))
        category = category_el.get_text(strip=True) if category_el else None
        summary = None
        for p in article.find_all("p"):
            text = p.get_text(strip=True)
            if len(text) > 30 and text != title and not text.startswith("By "):
                summary = text
                break
        date_str = time_el.get("datetime") or time_el.get_text(strip=True)
        pub = date_str
        try:
            pub = datetime.fromisoformat(date_str.replace("Z", "+00:00")).isoformat()
        except (ValueError, TypeError):
            pass
        url = f"{BASE_URL}/blog/{slug}"
        item_id = hashlib.md5(f"suno_blog_{slug}".encode()).hexdigest()
        entries.append(compact({
            "id": item_id, "source": "suno", "type": "blog",
            "title": title, "url": url, "summary": summary,
            "published_date": pub, "categories": [category] if category else [],
            "organization": "Suno",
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
