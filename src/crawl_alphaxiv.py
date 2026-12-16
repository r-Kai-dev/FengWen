"""Crawl alphaXiv hot papers explorer (SPA rendered)."""

import hashlib
import logging
import re
from datetime import datetime, timedelta, timezone

from bs4 import BeautifulSoup

from utils import (
    FEEDS_DIR, setup_logging, ensure_output_dir,
    load_feeds_config, compact, write_atom_feed,
)

setup_logging()
ensure_output_dir()
ORG_KEY = "alphaxiv"
BASE_URL = "https://www.alphaxiv.org"


def parse_date(date_str):
    if not date_str:
        return None
    for fmt in ("%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(date_str.strip(), fmt).replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue
    return None


def _parse_relative_date(text):
    if not text:
        return None
    m = re.search(r"(\d+)\s+(minute|hour|day|week|month|year)s?\s+ago", text)
    if not m:
        return parse_date(text)
    value = int(m.group(1))
    unit = m.group(2)
    now = datetime.now(timezone.utc)
    if unit == "minute":
        return (now - timedelta(minutes=value)).isoformat()
    if unit == "hour":
        return (now - timedelta(hours=value)).isoformat()
    if unit == "day":
        return (now - timedelta(days=value)).isoformat()
    if unit == "week":
        return (now - timedelta(weeks=value)).isoformat()
    if unit == "month":
        return (now - timedelta(days=30 * value)).isoformat()
    return (now - timedelta(days=365 * value)).isoformat()


def extract_papers(soup):
    posts = []
    seen = set()
    for link_el in soup.select("a[href^='/abs/']"):
        title = link_el.get_text(" ", strip=True)
        if not title or len(title) < 5:
            continue
        href = link_el.get("href", "")
        if not href or href in seen:
            continue
        seen.add(href)
        arxiv_id = href.replace("/abs/", "")

        card = link_el
        for _ in range(6):
            card = card.parent
            if not card:
                break
            classes = " ".join(card.get("class") or [])
            if "group/card" in classes:
                break
        card_text = card.get_text(" ", strip=True) if card else ""
        date_el = card.find("span", class_=lambda c: c and "mr-auto" in str(c)) if card else None
        date_str = date_el.get_text(strip=True) if date_el else ""
        if not date_str:
            m = re.search(r"\b(\d+\s+(?:minute|hour|day|week|month|year)s?\s+ago)\b", card_text)
            date_str = m.group(1) if m else ""
        pub = _parse_relative_date(date_str)
        if not pub:
            continue

        paper_url = f"{BASE_URL}{href}"
        item_id = hashlib.md5(f"alphaxiv_hot_{arxiv_id}".encode()).hexdigest()
        posts.append(compact({
            "id": item_id, "source": "alphaxiv", "type": "paper",
            "title": title, "url": paper_url, "published_date": pub,
            "categories": ["hot"], "organization": "alphaXiv",
        }))
        if len(posts) >= 5:
            break
    return posts


def run(page):
    config = load_feeds_config(ORG_KEY)
    p = config["pages"]["hot_papers"]
    logging.info("Navigating to %s", p["url"])
    page.goto(p["url"])
    page.wait_for_timeout(8000)
    soup = BeautifulSoup(page.content(), "html.parser")
    entries = extract_papers(soup)
    if not entries:
        logging.warning("No entries found")
        return
    entries.sort(key=lambda x: x.get("published_date", ""), reverse=True)
    write_atom_feed(FEEDS_DIR / p["output_file"], entries,
                    feed_title=p["label"], feed_link=p["url"],
                    feed_icon=config.get("favicon"))

if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
    page = browser.new_page()
    try:
        run(page)
    finally:
        browser.close()
        pw.stop()
