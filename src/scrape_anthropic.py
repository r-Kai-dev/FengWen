"""Scrape Anthropic news, research, and engineering blog pages.

Fetches HTML pages directly and writes Atom XML feeds — no intermediate caching.
"""

import hashlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone

from bs4 import BeautifulSoup

from utils import (
    FEEDS_DIR,
    setup_logging,
    ensure_output_dir,
    load_feeds_config,
    fetch_page,
    compact,
    write_atom_feed,
)

setup_logging()
ensure_output_dir()

ORG_KEY = "anthropic"
ORGANIZATION = "Anthropic"

# Class-name fragments used by the article links on each page type.
LINK_CLASS_HINTS = {
    "news": ("title-link", "tileLink", "info-link"),
    "research": ("metaTitleLink", "info-link", "tileLink"),
    "engineering": ("metaTitleLink", "info-link", "tileLink"),
}


def _parse_date(date_str):
    if not date_str:
        return None
    date_str = date_str.strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
        try:
            return datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            pass
    for fmt in ("%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(date_str, fmt).replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue
    return None


def _href_allowed(page_key, href):
    if page_key == "research":
        return href.startswith("/research/") or href.startswith("/institute/")
    if page_key == "engineering":
        return href.startswith("/research/")
    return href.startswith("/") and not href.startswith("//")


def extract_entries(soup, page_key, base_url, html=""):
    """Extract article cards from the current Anthropic site layout.

    Each card has a date near an anchor whose class marks it as an article
    title/tile/carousel link.  Iterating time elements keeps this resilient
    to CSS-module hash renames, which change frequently on anthropic.com.
    """
    hints = LINK_CLASS_HINTS.get(page_key, ())
    entries = []
    seen_urls = set()

    for time_el in soup.find_all("time"):
        date_text = time_el.get_text(strip=True) or time_el.get("datetime", "")
        published = _parse_date(date_text) or _parse_date(time_el.get("datetime", ""))
        if not published:
            continue

        ancestor = time_el
        matched = None
        for _ in range(6):
            ancestor = ancestor.parent
            if not ancestor:
                break
            candidates = []
            for a in ancestor.find_all("a", href=True):
                href = a.get("href", "")
                cls = " ".join(a.get("class") or [])
                if not any(hint in cls for hint in hints):
                    continue
                if not _href_allowed(page_key, href):
                    continue
                title_el = a.find(["h1", "h2", "h3"])
                title = title_el.get_text(" ", strip=True) if title_el else a.get_text(" ", strip=True)
                if not title:
                    continue
                candidates.append((a, href, title))
            if candidates:
                matched = candidates[0]
                break

        if not matched:
            continue
        anchor, href, title = matched
        url = href if href.startswith("http") else base_url.rstrip("/") + href
        if url in seen_urls:
            continue
        seen_urls.add(url)

        summary = None
        desc_el = anchor.find("p")
        if desc_el:
            summary = desc_el.get_text(" ", strip=True) or None

        item_id = hashlib.md5(f"{ORG_KEY}_{title}_{url}".encode()).hexdigest()
        entries.append(compact({
            "id": item_id,
            "source": ORG_KEY,
            "type": page_key,
            "title": title,
            "url": url,
            "summary": summary,
            "published_date": published,
            "organization": ORGANIZATION,
        }))

    return entries


# ═══════════════════════════════════════════════════════════════════
#  Dedup, date fallback, sort, write
# ═══════════════════════════════════════════════════════════════════

def _is_valid_date(item):
    """Check if an item's date was parsed from the page (not a current-time fallback)."""
    date_str = item.get("published_date", "")
    if not date_str:
        return False
    try:
        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        return (now - dt).total_seconds() >= 60
    except (ValueError, TypeError):
        return False


def _get_date(item):
    date_str = item.get("published_date", "")
    if date_str:
        try:
            return datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        except (ValueError, TypeError):
            pass
    return datetime.min.replace(tzinfo=timezone.utc)


def process_and_write(post_items, page, favicon):
    """Deduplicate, apply date fallbacks, sort, and write Atom feed."""
    dedup = [json.loads(s) for s in {json.dumps(d) for d in post_items}]
    dedup.sort(key=_get_date, reverse=True)

    valid_dates = [_get_date(item) for item in dedup if _is_valid_date(item)]
    if valid_dates:
        latest = max(valid_dates)
        fallback = (latest + timedelta(days=1)).replace(tzinfo=timezone.utc)
        logging.info(
            "Found %d posts with valid dates, latest: %s, fallback: %s",
            len(valid_dates), latest.date(), fallback.date(),
        )
    else:
        fallback = datetime.now(timezone.utc)
        logging.warning("No valid dates found, using current date as fallback")

    for item in dedup:
        if not _is_valid_date(item):
            item["published_date"] = fallback.isoformat()
            logging.info(
                "Applied fallback date to: %s...", item.get("title", "Unknown")[:50]
            )

    dedup.sort(key=_get_date, reverse=True)

    output_path = FEEDS_DIR / page["output_file"]
    write_atom_feed(
        output_path,
        dedup,
        feed_title=page["label"],
        feed_link=page["url"],
        feed_icon=favicon,
    )


# ═══════════════════════════════════════════════════════════════════
#  Main
# ═══════════════════════════════════════════════════════════════════

def main():
    config = load_feeds_config(ORG_KEY)
    base_url = config.get("base_url", "https://www.anthropic.com")
    favicon = config.get("favicon") or base_url.rstrip("/") + "/favicon.ico"

    all_entries = []
    for page_key, page in config["pages"].items():
        if page.get("combined"):
            continue
        logging.info("Fetching %s: %s", page["label"], page["url"])
        try:
            html = fetch_page(page["url"], impersonate="chrome131")
        except Exception as exc:
            logging.error("Failed to fetch %s: %s", page["url"], exc)
            continue

        soup = BeautifulSoup(html, "html.parser")
        entries = extract_entries(soup, page_key, base_url, html)

        if not entries:
            logging.warning("No entries found for %s", page_key)
            continue

        process_and_write(entries, page, favicon)
        all_entries.extend(entries)

    for page_key, page in config["pages"].items():
        if not page.get("combined") or not all_entries:
            continue
        # Deduplicate overlapping articles across the per-section pages by entry ID.
        combined = list({item.get("id", item["url"]): item for item in all_entries}.values())
        process_and_write(combined, page, favicon)


if __name__ == "__main__":
    main()
