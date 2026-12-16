"""Scrape Perplexity Research blog from the server-rendered listing page."""

import asyncio
import hashlib
import logging
import random
import re
from datetime import datetime, timezone

from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession

from utils import (
    FEEDS_DIR, setup_logging, ensure_output_dir,
    load_feeds_config, fetch_with_retry, compact, write_atom_feed,
)

HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
    "Sec-Ch-Ua": '"Chromium";v="146", "Google Chrome";v="146", "Not?A_Brand";v="99"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Linux"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}

setup_logging()
ensure_output_dir()
ORG_KEY = "perplexity_research"
PAGE_URL = "https://research.perplexity.ai/"


def _parse_date(date_str):
    if not date_str:
        return None
    date_str = date_str.strip()
    for fmt in ("%Y-%m-%d", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(date_str, fmt).replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue
    return None


def extract(html):
    soup = BeautifulSoup(html, "html.parser")
    entries = []
    seen = set()
    for a in soup.find_all("a", href=True):
        time_el = a.find("time")
        if not time_el:
            continue
        href = a["href"]
        if not href or href in seen:
            continue
        title = ""
        for span in a.find_all("span"):
            text = span.get_text(" ", strip=True)
            if len(text) > len(title) and not re.match(r"^[A-Z][a-z]{2} \d{1,2}, \d{4}$", text):
                title = text
        if not title:
            continue
        seen.add(href)
        date_str = time_el.get("datetime") or time_el.get_text(strip=True)
        pub = _parse_date(date_str)
        url = href if href.startswith("http") else f"https://research.perplexity.ai{href}"
        item_id = hashlib.md5(f"perplexity_research_{href}".encode()).hexdigest()
        entries.append(compact({
            "id": item_id, "source": "perplexity", "type": "research",
            "title": title, "url": url,
            "published_date": pub,
            "organization": "Perplexity AI",
        }))
    return entries


async def main():
    config = load_feeds_config(ORG_KEY)
    page = config["pages"]["research"]
    logging.info("Fetching %s: %s", page["label"], PAGE_URL)

    async with AsyncSession() as session:
        resp = await fetch_with_retry(session, PAGE_URL,
                                      impersonate="chrome146", timeout=30,
                                      headers=HEADERS, base_delay=random.uniform(1.5, 3.0))

    entries = extract(resp.text)
    if not entries:
        logging.warning("No entries found")
        return
    entries.sort(key=lambda x: x.get("published_date", "") or "", reverse=True)
    write_atom_feed(FEEDS_DIR / page["output_file"], entries,
                    feed_title=page["label"], feed_link=PAGE_URL,
                    feed_icon=config.get("favicon"))


if __name__ == "__main__":
    asyncio.run(main())
