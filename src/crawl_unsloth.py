"""Crawl Unsloth blog (SPA rendered)."""

import hashlib
import html as html_mod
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
ORG_KEY = "unsloth"
BASE_URL = "https://unsloth.ai"


def parse_date(date_str):
    if not date_str:
        return None
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(date_str.strip(), fmt).replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue
    return None


def extract_posts(soup):
    posts = []
    seen = set()
    for card in soup.select("article.ub-card"):
        link = card.select_one("a.ub-title[href*='/blog/']") or card.select_one("a[href*='/blog/']")
        if not link:
            continue
        href = link.get("href", "")
        if not href or href in seen:
            continue
        title = link.get_text(" ", strip=True)
        if not title or len(title) < 3:
            continue
        seen.add(href)
        date_el = card.find("time")
        date_str = date_el.get_text(strip=True) if date_el else ""
        pub = parse_date(date_str) or datetime.now(timezone.utc).isoformat()
        url = href if href.startswith("http") else f"{BASE_URL}{href}"
        slug = href.strip("/").split("/")[-1]
        item_id = hashlib.md5(f"unsloth_blog_{slug}".encode()).hexdigest()
        posts.append(compact({
            "id": item_id, "source": "unsloth", "type": "blog",
            "title": title, "url": url, "published_date": pub,
            "organization": "Unsloth",
        }))
    return posts


def _extract_from_js(js_text):
    """Fallback parser for the site's static blog markup embedded in its JS bundle."""
    posts = []
    seen = set()
    for raw in re.findall(r"<article class=ub-card.*?</article>", js_text, re.DOTALL):
        href_m = re.search(r'class=ub-title href="?([^" >]+)', raw)
        title_m = re.search(r'class=ub-title href="?[^" >]+"?>([^<]+)', raw)
        time_m = re.search(r"<time[^>]*>([^<]+)</time>", raw)
        if not href_m or not title_m or not time_m:
            continue
        href = href_m.group(1).strip('"')
        if "/blog/" not in href or href in seen:
            continue
        seen.add(href)
        pub = parse_date(time_m.group(1)) or datetime.now(timezone.utc).isoformat()
        slug = href.rstrip("/").split("/")[-1]
        posts.append(compact({
            "id": hashlib.md5(f"unsloth_blog_{slug}".encode()).hexdigest(),
            "source": "unsloth", "type": "blog",
            "title": html_mod.unescape(title_m.group(1).strip()), "url": href,
            "published_date": pub, "organization": "Unsloth",
        }))
    return posts


def run(page):
    config = load_feeds_config(ORG_KEY)
    p = config["pages"]["blog"]
    logging.info("Navigating to %s", p["url"])
    page.goto(p["url"])
    page.wait_for_timeout(3000)
    soup = BeautifulSoup(page.content(), "html.parser")
    entries = extract_posts(soup)
    if not entries:
        # Site can serve a Cloudflare challenge to headless Chromium; fall back
        # to the raw page + its modulepreload JS bundle (which embeds the cards).
        try:
            raw = fetch_page(p["url"], impersonate="chrome131")
            m = re.search(r'modulepreload" href="([^"]*_blog_[^"]*\.js)"', raw)
            if m:
                js_url = m.group(1)
                if js_url.startswith("/"):
                    js_url = BASE_URL + js_url
                entries = _extract_from_js(fetch_page(js_url, impersonate="chrome131"))
        except Exception as exc:
            logging.warning("Blog fallback failed: %s", exc)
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
