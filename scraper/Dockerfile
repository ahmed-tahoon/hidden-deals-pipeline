FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY scraper.py parsers.py ./

RUN useradd --system --uid 1001 scraper \
    && mkdir -p /data \
    && chown -R scraper:scraper /app /data
USER scraper

ENV SCRAPER_OUTPUT=/data/listings.json \
    SCRAPER_MAX_PAGES=5 \
    SCRAPER_DELAY=1.0 \
    LOG_LEVEL=INFO

ENTRYPOINT ["python", "scraper.py"]
