# Hidden Deals Pipeline — Question 1

A two-service pipeline that turns Edifice Group's public listings page into a queryable JSON API. The Python scraper extracts property data into `listings.json`, and the Node.js Express service exposes it over HTTP with filters, sorting, and pagination.

```
hidden-deals-pipeline/
├── scraper/        # Python (requests + BeautifulSoup + tenacity)
├── api/            # Node.js / Express / TypeScript
├── data/           # listings.json (mounted volume in Docker)
├── docker-compose.yml
└── .env.example
```

## Quick start (Docker)

The fastest way to bring everything up:

```bash
cp .env.example .env
docker compose up --build
```

The scraper runs once, writes `listings.json` to a shared named volume, and exits. The API then starts and serves the data on `http://localhost:4000`.

To re-scrape later:

```bash
docker compose run --rm scraper --pages 8 --delay 1.0
docker compose restart api
```

## Quick start (local)

```bash
# Scraper
cd scraper
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scraper.py --pages 5 --delay 1.0

# API
cd ../api
npm install
LISTINGS_PATH=$(pwd)/../data/listings.json npm run dev
```

## Scraper

Targets `https://repossessedhousesforsale.com/properties/` and walks pagination via the `?pg=N` query parameter (the site's actual pagination scheme — `/page/N/` returns the same content as page 1, which is a footgun worth checking before assuming the WordPress default).

Each card is identified by `[itemtype="https://schema.org/House"]`, which gives stable selectors even when Tailwind class names change. The parser pulls:

- `title`, `link` from `a.archive-properties-title-link`
- `location` from `[itemprop="address"]`
- `price` from `[itemprop="value"]` (digits only, normalised to `int` and a `£`-prefixed display string)
- `bedrooms` / `bathrooms` from the `<meta itemprop="…">` tags (the visible numbers are intentionally blurred to push you toward the paywall)
- `image` from the first `.archive-properties-image-link img`
- `added_on` and `discount_label` (e.g. "Priced For Quick Sale") as nice-to-haves

### CLI

```
python scraper.py --pages 5 --delay 1.0 --timeout 20 --output ../data/listings.json
```

| Flag           | Default                    | Description                                    |
|----------------|----------------------------|------------------------------------------------|
| `--pages`      | `3` (env `SCRAPER_MAX_PAGES`) | Maximum pages to crawl. `0` means "all".     |
| `--delay`      | `1.0`                      | Base delay between page requests in seconds.   |
| `--timeout`    | `20`                       | Per-request timeout.                           |
| `--output`     | `../data/listings.json`    | Output path.                                   |
| `--log-level`  | `INFO`                     | Standard Python logging levels.                |

### Reliability

- HTTP retries with exponential backoff via `urllib3.Retry` (429/5xx) plus a top-level `tenacity` wrapper for connection errors
- Randomised delay (`--delay` + jitter) and rotating User-Agent across three desktop strings
- Atomic writes: results go to `listings.json.tmp` and rename, so the API never reads a half-written file
- If a page fails after retries, the scraper logs and continues; if a page returns zero listings, the crawl stops early
- The script refuses to overwrite `listings.json` with an empty result set

## API

`GET /api/listings`

Query parameters:

| Name           | Type             | Notes                                                            |
|----------------|------------------|------------------------------------------------------------------|
| `min_price`    | integer          | Inclusive lower bound. Listings with `price === null` are excluded. |
| `max_price`    | integer          | Inclusive upper bound. Validated `>= min_price`.                 |
| `location`     | string           | Case-insensitive substring against the postcode field.           |
| `search`       | string           | Free text against `title` + `location`.                          |
| `bedrooms`     | integer          | Exact match.                                                     |
| `sort`         | enum             | `price` · `title` · `location` · `added_on`.                     |
| `direction`    | enum             | `asc` (default) · `desc`.                                        |
| `limit`        | integer (1–200)  | Defaults to `20`.                                                |
| `offset`       | integer          | Pagination offset; defaults to `0`.                              |

Response shape:

```json
{
  "total": 59,
  "count": 20,
  "offset": 0,
  "limit": 20,
  "listings": [ /* Listing[] */ ],
  "scraped_at": 1778234243,
  "source": "repossessedhousesforsale.com",
  "filters": { "min_price": 100000, "sort": "price", "direction": "asc" }
}
```

Other endpoints:

- `GET /health` — liveness probe
- `GET /ready` — readiness probe (verifies `listings.json` is loadable)
- `GET /api/listings/:id` — single listing lookup

### Caching strategy

`ListingStore` keeps the parsed JSON in memory and re-reads from disk only when the file's `mtime` changes (with a 500 ms debounce). That way the API never blocks on disk I/O after the first request, and a fresh scrape becomes visible without restarting the container.

### Validation & errors

All query parameters go through a Zod schema. Invalid input returns `400` with a structured error body — the React UI surfaces those messages directly in its banner.

## Operational notes

- The scraper is **scheduled, not on-demand** — it runs once per `docker compose up`. Hook it into cron or a CI job for periodic refresh; treat the API as a read-only consumer.
- Default scrape size (5 pages × ~10 unique per page) intentionally stays small to be polite during a demo. Bump `SCRAPER_MAX_PAGES` for a fuller dataset.
- The site occasionally returns identical listings across consecutive pages (featured/sticky entries). The scraper de-duplicates by `id`.
- No personal or paywalled data is touched; everything extracted is publicly visible on the index page.

## Tech choices

| Concern               | Choice                       | Why                                                                  |
|-----------------------|------------------------------|----------------------------------------------------------------------|
| HTML parsing          | `lxml` via BeautifulSoup     | Fast, lenient, well-trodden                                          |
| Retries               | `urllib3.Retry` + `tenacity` | Per-request backoff plus a higher-level safety net                   |
| API runtime           | Express + TypeScript         | Small surface, fits the brief, type-safe filter layer                |
| Validation            | `zod`                        | Single source of truth for query params                              |
| Logger                | `pino` + `pino-http`         | Structured logs, low overhead                                        |
| Container base images | `python:3.12-slim`, `node:20-alpine` | Small footprint, regular security patches                    |
