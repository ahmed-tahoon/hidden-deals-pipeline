import type { ErrorRequestHandler } from "express";
import { ZodError } from "zod";
import { logger } from "../logger.js";

export const errorHandler: ErrorRequestHandler = (err, _req, res, _next) => {
  if (err instanceof ZodError) {
    res.status(400).json({
      error: "invalid_request",
      issues: err.errors.map((e) => ({ path: e.path.join("."), message: e.message })),
    });
    return;
  }

  const status = typeof err?.status === "number" ? err.status : 500;
  const message = err?.publicMessage ?? (status === 500 ? "Internal server error" : err?.message);

  if (status >= 500) {
    logger.error({ err }, "unhandled error");
  } else {
    logger.warn({ err, status }, "client error");
  }

  res.status(status).json({ error: message });
};
