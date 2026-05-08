import { promises as fs } from "node:fs";
import path from "node:path";
import { logger } from "../logger.js";
import type { ListingsFile } from "../types.js";

const RELOAD_DEBOUNCE_MS = 500;

export class ListingStore {
  private cache: ListingsFile | null = null;
  private mtimeMs = 0;
  private inflight: Promise<ListingsFile> | null = null;
  private lastCheckedAt = 0;

  constructor(private readonly filePath: string) {}

  get path(): string {
    return this.filePath;
  }

  async getAll(): Promise<ListingsFile> {
    const now = Date.now();
    if (this.cache && now - this.lastCheckedAt < RELOAD_DEBOUNCE_MS) {
      return this.cache;
    }
    if (this.inflight) {
      return this.inflight;
    }
    this.inflight = this.refresh().finally(() => {
      this.inflight = null;
    });
    return this.inflight;
  }

  private async refresh(): Promise<ListingsFile> {
    this.lastCheckedAt = Date.now();
    let stat;
    try {
      stat = await fs.stat(this.filePath);
    } catch (err) {
      if (this.cache) {
        logger.warn({ err }, "listings file unavailable, serving cached snapshot");
        return this.cache;
      }
      throw new Error(`Listings file not found at ${this.filePath}. Run the scraper first.`);
    }

    if (this.cache && stat.mtimeMs === this.mtimeMs) {
      return this.cache;
    }

    const raw = await fs.readFile(this.filePath, "utf-8");
    const parsed = JSON.parse(raw) as ListingsFile;
    if (!Array.isArray(parsed.listings)) {
      throw new Error("Invalid listings file: missing 'listings' array");
    }

    this.cache = parsed;
    this.mtimeMs = stat.mtimeMs;
    logger.info(
      { count: parsed.listings.length, scrapedAt: parsed.scraped_at, file: path.basename(this.filePath) },
      "loaded listings snapshot",
    );
    return parsed;
  }
}
