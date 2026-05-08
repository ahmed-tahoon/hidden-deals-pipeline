import path from "node:path";
import { fileURLToPath } from "node:url";
import compression from "compression";
import cors from "cors";
import express from "express";
import helmet from "helmet";
import { pinoHttp } from "pino-http";
import { logger } from "./logger.js";
import { errorHandler } from "./middleware/errorHandler.js";
import { buildListingsRouter } from "./routes/listings.js";
import { ListingStore } from "./services/listingStore.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_LISTINGS_PATH = path.resolve(__dirname, "../../data/listings.json");

const port = Number.parseInt(process.env.PORT ?? "4000", 10);
const listingsPath = process.env.LISTINGS_PATH ?? DEFAULT_LISTINGS_PATH;
const allowedOrigins = (process.env.CORS_ORIGINS ?? "*")
  .split(",")
  .map((origin) => origin.trim())
  .filter(Boolean);

const store = new ListingStore(listingsPath);

const app = express();
app.disable("x-powered-by");
app.use(helmet());
app.use(compression());
app.use(
  cors({
    origin: allowedOrigins.includes("*") ? true : allowedOrigins,
    methods: ["GET", "OPTIONS"],
  }),
);
app.use(pinoHttp({ logger, customLogLevel: (_req, res) => (res.statusCode >= 500 ? "error" : "info") }));

app.get("/health", (_req, res) => {
  res.json({ status: "ok", listings_path: path.basename(listingsPath) });
});

app.get("/ready", async (_req, res) => {
  try {
    const snapshot = await store.getAll();
    res.json({
      status: "ready",
      listings: snapshot.count,
      scraped_at: snapshot.scraped_at,
    });
  } catch (err) {
    logger.warn({ err }, "readiness check failed");
    res.status(503).json({ status: "not_ready", reason: (err as Error).message });
  }
});

app.use("/api", buildListingsRouter(store));

app.use((_req, res) => {
  res.status(404).json({ error: "not_found" });
});

app.use(errorHandler);

app.listen(port, () => {
  logger.info({ port, listingsPath }, "API listening");
});
