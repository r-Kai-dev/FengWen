"""Crawl Perplexity Hub Blog (Playwright — GitHub Actions compatible)."""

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
ORG_KEY = "perplexity_blog"
PAGE_URL = "https://www.perplexity.ai/hub/blog"
BLOG_BASE = "https://www.perplexity.ai/hub/blog"


def _parse_date(date_str):
    for fmt in ("%Y-%m-%d", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(date_str.strip(), fmt).replace(tzinfo=timezone.utc).isoformat()
        except (ValueError, AttributeError):
            continue
    return None


def extract(html):
    soup = BeautifulSoup(html, "html.parser")
    entries = []
    seen = set()
    for a in soup.select('a[href^="/hub/blog/"]'):
        href = a.get("href", "")
        if not href or "/category/" in href or href in seen:
            continue
        spans = a.find_all("span")
        title = ""
        summary = ""
        date_str = ""
        time_el = a.find("time")
        if time_el:
            date_str = time_el.get("datetime") or time_el.get_text(strip=True)
        for span in spans:
            text = span.get_text(" ", strip=True)
            if not text:
                continue
            m = re.search(r"[A-Z][a-z]{2} \d{1,2}, \d{4}", text)
            if m and not date_str:
                date_str = m.group(0)
            cls = " ".join(span.get("class") or [])
            if "mt-3 block text-pretty" in cls and len(text) > len(summary):
                summary = text
            elif "font-serif" in cls and "text-base" not in cls and len(text) > len(title):
                title = text
        if not title:
            for span in spans:
                text = span.get_text(" ", strip=True)
                if len(text) > len(title) and not re.search(r"[A-Z][a-z]{2} \d{1,2}, \d{4}", text):
                    title = text
        if not title:
            continue
        seen.add(href)
        slug = href.rstrip("/").split("/")[-1]
        url = f"https://www.perplexity.ai{href}" if href.startswith("/") else href
        item_id = hashlib.md5(f"perplexity_blog_{slug}".encode()).hexdigest()
        entries.append(compact({
            "id": item_id, "source": "perplexity", "type": "blog",
            "title": title, "url": url, "summary": summary,
            "published_date": _parse_date(date_str) or None,
            "organization": "Perplexity AI",
        }))
    return entries


def run(page):
    config = load_feeds_config(ORG_KEY)
    p = config["pages"]["blog"]
    logging.info("Crawling %s: %s", p["label"], PAGE_URL)
    entries = []
    try:
        page.goto(PAGE_URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)
        entries = extract(page.content())
    except Exception as exc:
        logging.warning("Browser fetch failed: %s", exc)
    if not entries:
        try:
            entries = extract(fetch_page(PAGE_URL, impersonate="chrome146"))
        except Exception as exc:
            logging.warning("HTTP fallback failed: %s", exc)
    if not entries:
        logging.warning("No entries found (page title: %s)", page.title())
        return
    entries.sort(key=lambda x: x.get("published_date", "") or "", reverse=True)
    write_atom_feed(FEEDS_DIR / p["output_file"], entries,
                    feed_title=p["label"], feed_link=PAGE_URL,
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
