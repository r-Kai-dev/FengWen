"""Fetch Cognition blog posts from the server-rendered blog page."""

import asyncio
import hashlib
import logging
from datetime import datetime, timezone

from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession

from utils import (
    FEEDS_DIR, setup_logging, ensure_output_dir,
    load_feeds_config, fetch_with_retry, compact, write_atom_feed,
)

setup_logging()
ensure_output_dir()
ORG_KEY = "cognition"


def _parse_date(date_str: str) -> str:
    """Normalize a card datetime/date string to ISO-8601."""
    if not date_str:
        return datetime.now(timezone.utc).isoformat()
    try:
        return datetime.fromisoformat(date_str.replace("Z", "+00:00")).isoformat()
    except ValueError:
        pass
    for fmt in ("%m.%d.%y", "%Y.%m.%d"):
        try:
            return datetime.strptime(date_str.strip(), fmt).replace(
                tzinfo=timezone.utc
            ).isoformat()
        except ValueError:
            continue
    return date_str


async def main():
    config = load_feeds_config(ORG_KEY)
    favicon = config.get("favicon")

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
        for a in soup.select('a[href^="/blog/"]'):
            title_el = a.find(["h1", "h2", "h3"])
            time_el = a.find("time")
            if not title_el or not time_el:
                continue
            href = a.get("href", "")
            if not href or href in seen:
                continue
            title = title_el.get_text(" ", strip=True)
            if not title:
                continue
            seen.add(href)
            desc_el = a.find("p")
            summary = desc_el.get_text(" ", strip=True) if desc_el else None
            date_str = time_el.get("datetime") or time_el.get_text(strip=True)
            entries.append(compact({
                "title": title,
                "url": f"https://cognition.com{href}",
                "id": hashlib.md5(f"{ORG_KEY}_{href}".encode()).hexdigest(),
                "published_date": _parse_date(date_str),
                "summary": summary,
                "organization": "Cognition",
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
