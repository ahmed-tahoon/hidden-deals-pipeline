from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from typing import Optional

from bs4 import BeautifulSoup, Tag


PRICE_PATTERN = re.compile(r"[\d,]+")
TITLE_TAIL_PATTERN = re.compile(r"\bin\s+(.+?)\s*$", re.IGNORECASE)
POSTCODE_PATTERN = re.compile(
    r"^[A-Z]{1,2}\d{1,2}[A-Z]?(?:\s+\d[A-Z]{2})?$",
    re.IGNORECASE,
)


@dataclass
class Listing:
    id: str
    title: str
    price: Optional[int]
    price_display: str
    location: str
    city: Optional[str]
    link: str
    image: Optional[str]
    bedrooms: Optional[int]
    bathrooms: Optional[int]
    added_on: Optional[str]
    discount_label: Optional[str]
    source: str = "repossessedhousesforsale.com"

    def as_dict(self) -> dict:
        return asdict(self)


def _text(node: Optional[Tag]) -> str:
    return node.get_text(strip=True) if node else ""


def _parse_price(raw: str) -> tuple[Optional[int], str]:
    if not raw:
        return None, ""
    match = PRICE_PATTERN.search(raw)
    if not match:
        return None, raw.strip()
    digits = match.group(0).replace(",", "")
    try:
        return int(digits), f"£{int(digits):,}"
    except ValueError:
        return None, raw.strip()


def parse_title_location(title: str) -> tuple[Optional[str], Optional[str]]:
    """Pull a (city, postcode) pair out of a listing title.

    Titles follow the pattern '<beds/type> for sale in <street>, <town>, <postcode>'.
    The full street address sits behind a paywall in the page itself; the city and
    postcode are the only locality signals exposed reliably outside the gate.
    """
    if not title:
        return None, None
    tail = TITLE_TAIL_PATTERN.search(title)
    if not tail:
        return None, None
    parts = [segment.strip() for segment in tail.group(1).split(",") if segment.strip()]
    if not parts:
        return None, None

    postcode: Optional[str] = None
    if POSTCODE_PATTERN.match(parts[-1]):
        postcode = parts[-1].upper()
        candidates = parts[:-1]
    else:
        candidates = parts

    city: Optional[str] = None
    for segment in reversed(candidates):
        if POSTCODE_PATTERN.match(segment):
            continue
        city = segment
        break

    return city, postcode


def _parse_meta_int(card: Tag, prop: str) -> Optional[int]:
    meta = card.find("meta", attrs={"itemprop": prop})
    if not meta:
        return None
    try:
        return int(meta.get("content", "").strip())
    except (TypeError, ValueError):
        return None


def _extract_listing_id(link: str) -> str:
    match = re.search(r"/properties/(\d+)", link)
    return match.group(1) if match else ""


def parse_listing_card(card: Tag) -> Optional[Listing]:
    title_link = card.select_one("a.archive-properties-title-link")
    if not title_link:
        return None

    href = title_link.get("href", "").strip()
    listing_id = _extract_listing_id(href)
    if not listing_id:
        return None

    title = title_link.get_text(strip=True)

    city, postcode_from_title = parse_title_location(title)

    address_node = card.find(attrs={"itemprop": "address"})
    address_postcode = _text(address_node)
    location = postcode_from_title or address_postcode

    price_node = card.find(attrs={"itemprop": "value"})
    price_value, price_display = _parse_price(_text(price_node))

    image_node = card.select_one("a.archive-properties-image-link img")
    image = image_node.get("src") if image_node else None

    bedrooms = _parse_meta_int(card, "numberOfBedrooms")
    bathrooms = _parse_meta_int(card, "numberOfFullBathrooms")

    added_on = None
    for div in card.find_all("div"):
        text = div.get_text(strip=True)
        if text.startswith("Added on"):
            added_on = text.replace("Added on", "").strip()
            break

    discount_label = None
    stamp = card.select_one(".stamps")
    if stamp:
        discount_label = stamp.get_text(strip=True)

    return Listing(
        id=listing_id,
        title=title,
        price=price_value,
        price_display=price_display,
        location=location,
        city=city,
        link=href,
        image=image,
        bedrooms=bedrooms,
        bathrooms=bathrooms,
        added_on=added_on,
        discount_label=discount_label,
    )


def parse_listings_page(html: str) -> list[Listing]:
    soup = BeautifulSoup(html, "lxml")
    cards = soup.select('[itemtype="https://schema.org/House"]')
    listings: list[Listing] = []
    for card in cards:
        parsed = parse_listing_card(card)
        if parsed:
            listings.append(parsed)
    return listings


def detect_total_pages(html: str) -> int:
    soup = BeautifulSoup(html, "lxml")
    page_numbers = [
        int(a.get_text(strip=True))
        for a in soup.select("a.page-numbers, span.page-numbers")
        if a.get_text(strip=True).isdigit()
    ]
    return max(page_numbers) if page_numbers else 1
