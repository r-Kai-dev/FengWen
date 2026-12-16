"""Scrape Vals AI news page."""

import hashlib
import html as html_mod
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
ORG_KEY = "vals"
BASE_URL = "https://www.vals.ai"


def parse_date(date_str):
    """Parse MM/DD/YYYY date string."""
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str.strip(), "%m/%d/%Y").replace(tzinfo=timezone.utc).isoformat()
    except ValueError:
        return None


def extract_articles(soup):
    entries = []
    seen = set()
    for a in soup.find_all("a", href=True):
        classes = " ".join(a.get("class") or [])
        if "group flex w-full flex-col" not in classes:
            continue
        href = a.get("href", "")
        title_el = a.find("h3") or a.find("p", class_=lambda c: c and "foreground-primary" in str(c))
        if not title_el or not href:
            continue
        title = html_mod.unescape(title_el.get_text(" ", strip=True))
        if not title:
            continue
        text = a.get_text(" ", strip=True)
        m = re.search(r"\b(\d{2}/\d{2}/\d{4})\b", text)
        if not m:
            continue
        full_url = href if href.startswith("http") else f"{BASE_URL}{href}"
        if full_url in seen:
            continue
        seen.add(full_url)
        pub = parse_date(m.group(1)) or datetime.now(timezone.utc).isoformat()
        item_id = hashlib.md5(f"vals_article_{title}_{href}".encode()).hexdigest()
        entries.append(compact({
            "id": item_id,
            "title": title,
            "url": full_url,
            "published_date": pub,
            "organization": "Vals AI",
        }))
    return entries


def main():
    config = load_feeds_config(ORG_KEY)
    favicon = config.get("favicon")

    for page_key, page in config["pages"].items():
        logging.info("Fetching %s: %s", page["label"], page["url"])
        html = fetch_page(page["url"], impersonate="chrome131")
        soup = BeautifulSoup(html, "html.parser")
        entries = extract_articles(soup)

        if not entries:
            logging.warning("No entries for %s", page_key)
            continue

        entries.sort(key=lambda x: x.get("published_date", ""), reverse=True)
        write_atom_feed(FEEDS_DIR / page["output_file"], entries,
                        feed_title=page["label"], feed_link=page["url"],
                        feed_icon=favicon)


if __name__ == "__main__":
    main()
