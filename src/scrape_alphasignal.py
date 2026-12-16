"""Scrape AlphaSignal news from Next.js RSC payload."""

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
ORG_KEY = "alphasignal"
BASE_URL = "https://alphasignal.ai"


def extract(html):
    soup = BeautifulSoup(html, "html.parser")
    entries = []
    seen = set()
    for article in soup.find_all("article"):
        link = article.select_one("a.story-link") or article.find("a", href=True)
        if not link:
            continue
        href = link.get("href", "")
        if not href or href in seen:
            continue
        title_el = article.find("h2") or link
        title = title_el.get_text(strip=True)
        if not title:
            continue
        seen.add(href)
        url = href if href.startswith("http") else f"{BASE_URL}{href}"
        time_el = article.find("time")
        pub = time_el.get("datetime") if time_el else None
        if pub:
            try:
                pub = datetime.fromisoformat(pub.replace("Z", "+00:00")).isoformat()
            except (ValueError, TypeError):
                pass
        summary_el = article.find("p", class_=lambda c: c and "words" in str(c)) or article.find("p")
        summary = summary_el.get_text(strip=True) if summary_el else None
        source_el = article.find("b")
        source_name = source_el.get_text(strip=True) if source_el else "AlphaSignal"
        item_id = hashlib.md5(f"alphasignal_news_{url}".encode()).hexdigest()
        entries.append(compact({
            "id": item_id, "source": "alphasignal", "type": "news",
            "title": title, "url": url, "summary": summary,
            "published_date": pub, "organization": source_name,
        }))
    return entries


def main():
    config = load_feeds_config(ORG_KEY)
    page = config["pages"]["news"]
    logging.info("Fetching %s: %s", page["label"], page["url"])
    html = fetch_page(page["url"], impersonate="chrome131")
    entries = extract(html)
    if not entries:
        logging.warning("No entries found")
        return
    entries.sort(key=lambda x: x.get("published_date", ""), reverse=True)
    write_atom_feed(FEEDS_DIR / page["output_file"], entries,
                    feed_title=page["label"], feed_link=page["url"],
                    feed_author="AlphaSignal",
                    feed_icon=config.get("favicon"))

if __name__ == "__main__":
    main()
