"""Fetch Lovable blog posts from the Next.js page (SSR HTML)."""

import hashlib
import json
import logging
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from utils import (
    FEEDS_DIR, setup_logging, ensure_output_dir,
    load_feeds_config, fetch_page, compact, write_atom_feed,
)

setup_logging()
ensure_output_dir()
ORG_KEY = "lovable"


def parse_blog_posts(html: str) -> list[dict]:
    """Extract blog post cards from the server-rendered HTML."""
    soup = BeautifulSoup(html, "html.parser")
    posts = []
    seen_hrefs = set()

    for a in soup.select('a[href^="/blog/"]'):
        href = a.get("href", "")
        title_el = a.find(["h1", "h2", "h3"])
        time_el = a.find("time")
        if not href or not title_el or not time_el or href in seen_hrefs:
            continue
        title = title_el.get_text(" ", strip=True)
        if not title:
            continue
        seen_hrefs.add(href)

        date_str = time_el.get("datetime") or time_el.get_text(strip=True)
        pub_date = date_str
        try:
            pub_date = datetime.fromisoformat(date_str.replace("Z", "+00:00")).isoformat()
        except (ValueError, TypeError):
            pass

        desc_el = a.find("p")
        summary = desc_el.get_text(strip=True) if desc_el else None
        entry_id = hashlib.md5(f"{ORG_KEY}_{href}".encode()).hexdigest()

        posts.append(compact({
            "title": title,
            "url": f"https://lovable.dev{href}",
            "id": entry_id,
            "published_date": pub_date,
            "summary": summary,
            "organization": "Lovable",
        }))

    return posts


def main():
    config = load_feeds_config(ORG_KEY)
    favicon = config.get("favicon")

    for page_key, page in config["pages"].items():
        logging.info("Fetching %s: %s", page["label"], page["url"])
        html = fetch_page(page["url"], impersonate="chrome131")
        raw_posts = parse_blog_posts(html)

        if not raw_posts:
            logging.warning("No posts found for %s", page_key)
            continue

        entries = [json.loads(s) for s in {json.dumps(p, sort_keys=True) for p in raw_posts}]
        entries.sort(key=lambda x: x.get("published_date", ""), reverse=True)

        logging.info("Parsed %d entries for %s", len(entries), page_key)

        write_atom_feed(FEEDS_DIR / page["output_file"], entries,
                        feed_title=page["label"],
                        feed_link=page.get("feed_link", page["url"]),
                        feed_icon=favicon)


if __name__ == "__main__":
    main()
