"""Fetch 喷嚏图卦 posts from the Dapenti channel search API."""

import asyncio
import hashlib
import logging
from datetime import datetime, timedelta, timezone

from curl_cffi.requests import AsyncSession

from utils import (
    FEEDS_DIR, setup_logging, ensure_output_dir,
    load_feeds_config, fetch_with_retry, compact, write_atom_feed,
)

setup_logging()
ensure_output_dir()
ORG_KEY = "dapenti"
BASE_URL = "https://www.dapenti.com"
CHANNEL_URL = f"{BASE_URL}/blog/member-channel.asp?channel=tugua"
API_URL = f"{BASE_URL}/blog/member-search/api.asp"
HEADERS = {
    "Referer": CHANNEL_URL,
    "Accept": "application/json, text/plain, */*",
}


def _parse_time(hit):
    raw = (hit.get("addtime") or hit.get("add_date") or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw, fmt).replace(
                tzinfo=timezone(timedelta(hours=8))
            )
            return dt.astimezone(timezone.utc).isoformat()
        except ValueError:
            continue
    return datetime.now(timezone.utc).isoformat()


async def fetch_entries(limit=30):
    async with AsyncSession() as session:
        response = await fetch_with_retry(
            session, API_URL,
            params={
                "channel": "tugua",
                "sort": "newest",
                "cursor": 0,
                "limit": limit,
            },
            impersonate="chrome131", timeout=20, headers=HEADERS,
        )
        data = response.json()

    entries = []
    for hit in data.get("hits", []):
        title = (hit.get("topic") or "").strip()
        if "喷嚏图卦" not in title:
            continue
        hit_id = str(hit.get("id", ""))
        source_url = hit.get("source_url") or ""
        if not source_url and hit_id:
            source_url = f"/blog/more-new-v5.asp?name=xilei&id={hit_id}"
        if not source_url:
            continue
        url = source_url if source_url.startswith("http") else f"{BASE_URL}{source_url}"
        subject = hit.get("subject_name")
        entries.append(compact({
            "id": hashlib.md5(f"dapenti_tugua_{hit_id}_{title}".encode()).hexdigest(),
            "source": ORG_KEY,
            "type": "tugua",
            "title": title,
            "url": url,
            "summary": (hit.get("snippet") or "").strip() or None,
            "published_date": _parse_time(hit),
            "categories": [subject] if subject else [],
            "organization": "喷嚏网",
        }))
    return entries


async def main():
    config = load_feeds_config(ORG_KEY)
    page = config["pages"]["tugua"]
    logging.info("Fetching %s: %s", page["label"], CHANNEL_URL)
    entries = await fetch_entries(limit=page.get("limit", 30))
    if not entries:
        logging.warning("No entries found")
        return
    entries.sort(key=lambda x: x.get("published_date", ""), reverse=True)
    write_atom_feed(FEEDS_DIR / page["output_file"], entries,
                    feed_title=page["label"], feed_link=page["url"],
                    feed_icon=config.get("favicon"))


if __name__ == "__main__":
    asyncio.run(main())
