"""Fetch Microsoft AI blog posts from the WordPress listing page."""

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
ORG_KEY = "microsoft_ai"


def _extract_date_from_article(url: str) -> str:
    """Visit an article page and extract datePublished from JSON-LD."""
    try:
        html = fetch_page(url, impersonate="chrome131")
        match = re.search(r'"datePublished":"([^"]+)"', html)
        if match:
            return match.group(1)
    except Exception as exc:
        logging.warning("Failed to fetch date from %s: %s", url, exc)
    return ""


def main():
    config = load_feeds_config(ORG_KEY)
    favicon = config.get("favicon")

    for page_key, page in config["pages"].items():
        logging.info("Fetching %s: %s", page["label"], page["url"])
        html = fetch_page(page["url"] + "?subject=all", impersonate="chrome131")
        soup = BeautifulSoup(html, "html.parser")

        entries = []
        seen = set()
        for article in soup.find_all("article"):
            heading = article.find(["h2", "h3"])
            link = heading.find("a", href=True) if heading else article.find(
                "a", href=re.compile(r"https?://microsoft\.ai/news/")
            )
            if not link:
                link = article.find("a", href=re.compile(r"https?://microsoft\.ai/news/"))
            if not link:
                continue
            href = link.get("href", "").strip()
            if not href or href in seen:
                continue

            title = heading.get_text(" ", strip=True) if heading else link.get_text(" ", strip=True)
            if not title:
                continue
            seen.add(href)

            time_el = article.find("time")
            pub_date = None
            if time_el:
                pub_date = time_el.get("datetime") or time_el.get_text(strip=True)
            if not pub_date:
                text = article.get_text(" ", strip=True)
                m = re.search(r"([A-Z][a-z]+ \d{1,2}, \d{4})", text)
                if m:
                    try:
                        pub_date = datetime.strptime(m.group(1), "%B %d, %Y").replace(
                            tzinfo=timezone.utc
                        ).isoformat()
                    except ValueError:
                        pass
            if not pub_date:
                pub_date = _extract_date_from_article(href)

            entry_id = hashlib.md5(f"{ORG_KEY}_{href}".encode()).hexdigest()
            entries.append(compact({
                "title": title.strip(),
                "url": href,
                "id": entry_id,
                "published_date": pub_date,
                "organization": "Microsoft AI",
            }))

        logging.info("Parsed %d entries for %s", len(entries), page_key)

        if entries:
            write_atom_feed(FEEDS_DIR / page["output_file"], entries,
                            feed_title=page["label"],
                            feed_link=page["url"],
                            feed_icon=favicon)


if __name__ == "__main__":
    main()
