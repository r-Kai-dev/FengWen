"""Crawl xAI news page (Playwright — GitHub Actions compatible)."""

import hashlib
import json
import logging
import re
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from utils import (
    FEEDS_DIR, setup_logging, ensure_output_dir,
    load_feeds_config, compact, write_atom_feed,
)

setup_logging()
ensure_output_dir()
ORG_KEY = "xai"
BASE_URL = "https://x.ai"


def parse_date(date_str):
    if not date_str:
        return None
    for fmt in ("%Y-%m-%d", "%b %d, %Y", "%B %d, %Y", "%b %Y"):
        try:
            return datetime.strptime(date_str.strip(), fmt).replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue
    return None


def extract_posts(soup):
    posts = []
    seen = set()
    for li in soup.find_all("li"):
        time_el = li.find("time")
        link = li.find("a", href=re.compile(r"^/news/"))
        if not time_el or not link:
            continue
        href = link.get("href", "")
        if not href or href in seen:
            continue
        heading = li.find(["h2", "h3"])
        if heading:
            title = heading.get_text(" ", strip=True)
        else:
            sr = link.find(class_="sr-only")
            title = sr.get_text(" ", strip=True).lstrip(": ").strip() if sr else ""
            if not title or title.startswith("Read post"):
                title = link.get_text(" ", strip=True)
                title = re.sub(r"^Read post\s*:?\s*", "", title).strip()
                title = re.sub(
                    r"^(Product|Company|API)\s+(?:[A-Z][a-z]{2} \d{1,2}, \d{4}|[A-Z][a-z]{2} \d{4})\s+",
                    "",
                    title,
                ).strip()
                title = re.sub(r"\s+[A-Z][a-z]{2} \d{4}$", "", title).strip()
        if not title:
            continue
        seen.add(href)
        date_str = time_el.get("datetime") or time_el.get_text(strip=True)
        pub = parse_date(date_str) or datetime.now(timezone.utc).isoformat()
        url = f"{BASE_URL}{href}"
        item_id = hashlib.md5(f"x-ai_news_{title}_{href}".encode()).hexdigest()
        posts.append(compact({
            "id": item_id, "source": "x-ai", "type": "news",
            "title": title, "url": url,
            "published_date": pub, "organization": "xAI",
        }))
    return posts


def run(page):
    config = load_feeds_config(ORG_KEY)
    p = config["pages"]["news"]
    logging.info("Crawling %s: %s", p["label"], p["url"])
    page.goto(p["url"])
    page.wait_for_timeout(3000)
    soup = BeautifulSoup(page.content(), "html.parser")

    entries = extract_posts(soup)
    if not entries:
        logging.warning("No entries found")
        return
    entries = [json.loads(s) for s in {json.dumps(d) for d in entries}]
    entries.sort(key=lambda x: x.get("published_date", ""), reverse=True)

    write_atom_feed(FEEDS_DIR / p["output_file"], entries,
                    feed_title=p["label"], feed_link=p["url"],
                    feed_icon=config.get("favicon"))


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    browser = pw.chromium.launch(
        headless=True,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-dev-shm-usage",
        ],
    )
    context = browser.new_context(
        viewport={"width": 1920, "height": 1080},
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    )
    page = context.new_page()
    page.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', { get: () => false });
        Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
        Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
        window.chrome = { runtime: {} };
        const oq = window.navigator.permissions.query;
        window.navigator.permissions.query = (p) => (
            p.name === 'notifications' ? Promise.resolve({ state: 'denied' }) : oq(p)
        );
    """)
    try:
        run(page)
    finally:
        browser.close()
        pw.stop()
