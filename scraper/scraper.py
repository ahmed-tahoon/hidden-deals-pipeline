from __future__ import annotations

import argparse
import json
import logging
import os
import random
import sys
import time
import warnings
from pathlib import Path
from typing import Iterator

import requests

warnings.filterwarnings("ignore", message="urllib3 v2 only supports OpenSSL")
from requests.adapters import HTTPAdapter
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)
from urllib3.util.retry import Retry

from parsers import Listing, detect_total_pages, parse_listings_page


BASE_URL = "https://repossessedhousesforsale.com/properties/"
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "data" / "listings.json"

USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
]

logger = logging.getLogger("hidden-deals.scraper")


def build_session(timeout: int) -> requests.Session:
    session = requests.Session()
    retry_policy = Retry(
        total=4,
        backoff_factor=1.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry_policy, pool_connections=4, pool_maxsize=4)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.request_timeout = timeout  # type: ignore[attr-defined]
    return session


@retry(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type((requests.RequestException,)),
)
def fetch_page(session: requests.Session, url: str) -> str:
    headers = {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-GB,en;q=0.9",
        "Cache-Control": "no-cache",
    }
    response = session.get(url, headers=headers, timeout=session.request_timeout)
    if response.status_code >= 400:
        raise requests.HTTPError(f"{response.status_code} on {url}")
    return response.text


def page_url(page: int) -> str:
    if page <= 1:
        return BASE_URL
    return f"{BASE_URL}?pg={page}"


def crawl(
    session: requests.Session,
    max_pages: int,
    delay: float,
) -> Iterator[Listing]:
    seen: set[str] = set()
    first_html = fetch_page(session, page_url(1))
    detected_total = detect_total_pages(first_html)
    pages_to_crawl = min(max_pages, detected_total) if max_pages > 0 else detected_total
    logger.info("Site reports %d total pages, crawling %d", detected_total, pages_to_crawl)

    for listing in parse_listings_page(first_html):
        if listing.id not in seen:
            seen.add(listing.id)
            yield listing

    for page in range(2, pages_to_crawl + 1):
        time.sleep(delay + random.uniform(0, 0.4))
        url = page_url(page)
        try:
            html = fetch_page(session, url)
        except requests.RequestException as exc:
            logger.warning("Skipping page %d after retries: %s", page, exc)
            continue

        page_listings = parse_listings_page(html)
        if not page_listings:
            logger.info("Empty page at %d, stopping", page)
            break

        new_count = 0
        for listing in page_listings:
            if listing.id in seen:
                continue
            seen.add(listing.id)
            new_count += 1
            yield listing
        logger.info("Page %d: parsed %d new listings (total %d)", page, new_count, len(seen))


def write_output(listings: list[Listing], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "scraped_at": int(time.time()),
        "source": "repossessedhousesforsale.com",
        "count": len(listings),
        "listings": [item.as_dict() for item in listings],
    }
    tmp_path = output_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp_path.replace(output_path)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scrape Edifice Group repossessed property listings.")
    parser.add_argument(
        "--pages",
        type=int,
        default=int(os.environ.get("SCRAPER_MAX_PAGES", "3")),
        help="Maximum pages to crawl. The site advertises 700+ pages; the default of 3 is a polite cap. Use 0 to crawl everything.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=float(os.environ.get("SCRAPER_DELAY", "1.5")),
        help="Base delay between page requests in seconds. Defaults to 1.5s plus jitter to stay polite.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=int(os.environ.get("SCRAPER_TIMEOUT", "20")),
        help="HTTP request timeout in seconds.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(os.environ.get("SCRAPER_OUTPUT", str(DEFAULT_OUTPUT))),
        help="Output JSON path.",
    )
    parser.add_argument(
        "--log-level",
        default=os.environ.get("LOG_LEVEL", "INFO"),
        help="Logging level (DEBUG, INFO, WARNING, ERROR).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    logging.basicConfig(
        level=args.log_level.upper(),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )

    session = build_session(args.timeout)
    started = time.time()
    listings: list[Listing] = []
    try:
        for listing in crawl(session, args.pages, args.delay):
            listings.append(listing)
    except KeyboardInterrupt:
        logger.warning("Interrupted; flushing %d listings collected so far", len(listings))

    if not listings:
        logger.error("No listings extracted; refusing to overwrite output file.")
        return 1

    write_output(listings, args.output)
    elapsed = time.time() - started
    logger.info("Saved %d listings to %s in %.1fs", len(listings), args.output, elapsed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
