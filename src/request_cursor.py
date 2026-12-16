"""Fetch Cursor blog posts from the server-rendered blog page."""

import asyncio
import hashlib
import logging

from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession

from utils import (
    FEEDS_DIR, setup_logging, ensure_output_dir,
    load_feeds_config, fetch_with_retry, compact, write_atom_feed,
)

setup_logging()
ensure_output_dir()
ORG_KEY = "cursor"


async def main():
    config = load_feeds_config(ORG_KEY)
    favicon = config.get("favicon")
    base_url = config["base_url"]

    for page_key, page in config["pages"].items():
        logging.info("Fetching %s: %s", page["label"], page["url"])
        async with AsyncSession() as session:
            response = await fetch_with_retry(
                session, page["url"],
                impersonate="chrome131", timeout=30,
            )
        soup = BeautifulSoup(response.text, "html.parser")

        entries = []
        seen = set()
        for a in soup.find_all("a", href=True):
            time_el = a.find("time")
            if not time_el:
                continue
            href = a["href"]
            if not href or href in seen:
                continue
            title_el = (
                a.find(["h1", "h2", "h3"])
                or a.find("p", class_=lambda c: c and "type-base" in str(c))
                or a.find("p")
            )
            title = title_el.get_text(" ", strip=True) if title_el else ""
            if not title:
                continue
            seen.add(href)
            url = href if href.startswith("http") else f"{base_url}{href}"
            pub = time_el.get("datetime") or time_el.get_text(strip=True)
            entry_id = hashlib.md5(f"{ORG_KEY}_{href}".encode()).hexdigest()
            entries.append(compact({
                "title": title,
                "url": url,
                "id": entry_id,
                "published_date": pub,
                "organization": "Cursor",
            }))

        if not entries:
            logging.warning("No posts found for %s", page_key)
            continue

        logging.info("Parsed %d entries for %s", len(entries), page_key)
        write_atom_feed(FEEDS_DIR / page["output_file"], entries,
                        feed_title=page["label"],
                        feed_link=page.get("feed_link", page["url"]),
                        feed_icon=favicon)


if __name__ == "__main__":
    asyncio.run(main())
