"""Scrape DeepLearning.AI The Batch page."""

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
ORG_KEY = "deeplearning_ai"

HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Cache-Control": "no-cache",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}


def parse_datetime_attr(dt_str):
    if not dt_str:
        return None
    try:
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00")).isoformat()
    except ValueError:
        return None


def extract_posts(soup):
    posts = []
    seen = set()
    for article in soup.find_all("article"):
        main_link = article.find("a", href=re.compile(r"^/the-batch/(?!tag/)"))
        if not main_link:
            continue
        href = main_link.get("href", "")
        if not href or href in seen:
            continue
        title_el = article.find("h2") or article.find("h3")
        title = main_link.get("aria-label", "").strip()
        if not title and title_el:
            title = title_el.get_text(strip=True)
        if not title:
            continue
        seen.add(href)
        url = f"https://www.deeplearning.ai{href}"

        desc_el = article.find("p", class_=lambda c: c and "line-clamp" in str(c))
        if not desc_el:
            desc_el = next((p for p in article.find_all("p") if len(p.get_text(strip=True)) > 20), None)
        description = desc_el.get_text(strip=True) if desc_el else ""

        pub = None
        time_el = article.find("time")
        if time_el:
            pub = parse_datetime_attr(time_el.get("datetime", ""))
        if not pub:
            text = article.get_text(" ", strip=True)
            m = re.search(r"([A-Z][a-z]{2} \d{1,2}, \d{4})", text)
            if m:
                try:
                    pub = datetime.strptime(m.group(1), "%b %d, %Y").replace(tzinfo=timezone.utc).isoformat()
                except ValueError:
                    pass
        if not pub:
            pub = datetime.now(timezone.utc).isoformat()

        item_id = hashlib.md5(f"deeplearning_ai_{title}_{url}".encode()).hexdigest()
        posts.append(compact({
            "id": item_id, "source": "deeplearning_ai", "type": "newsletter",
            "title": title, "url": url, "summary": description,
            "published_date": pub, "organization": "DeepLearning.AI",
        }))
    return posts


def main():
    config = load_feeds_config(ORG_KEY)
    page = config["pages"]["the_batch"]
    logging.info("Fetching %s: %s", page["label"], page["url"])
    html = fetch_page(page["url"], impersonate="chrome131", headers=HEADERS)
    soup = BeautifulSoup(html, "html.parser")
    entries = extract_posts(soup)
    if not entries:
        logging.warning("No entries found")
        return
    entries.sort(key=lambda x: x.get("published_date", ""), reverse=True)
    write_atom_feed(FEEDS_DIR / page["output_file"], entries,
                    feed_title=page["label"], feed_link=page["url"],
                    feed_icon=config.get("favicon"))

if __name__ == "__main__":
    main()
