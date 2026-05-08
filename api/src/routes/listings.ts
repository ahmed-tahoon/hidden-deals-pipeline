import { Router } from "express";
import { z } from "zod";
import {
  filterListings,
  type ListingsQuery,
  type SortField,
  type SortDirection,
} from "../services/filterListings.js";
import { ListingStore } from "../services/listingStore.js";

const positiveInt = z
  .string()
  .regex(/^\d+$/, "must be a positive integer")
  .transform((v) => Number.parseInt(v, 10));

const querySchema = z
  .object({
    min_price: positiveInt.optional(),
    max_price: positiveInt.optional(),
    location: z.string().min(1).max(64).optional(),
    search: z.string().min(1).max(128).optional(),
    bedrooms: positiveInt.optional(),
    sort: z.enum(["price", "title", "location", "added_on"]).optional(),
    direction: z.enum(["asc", "desc"]).optional(),
    limit: z
      .string()
      .regex(/^\d+$/)
      .transform((v) => Number.parseInt(v, 10))
      .refine((n) => n >= 1 && n <= 200, "limit must be between 1 and 200")
      .optional(),
    offset: positiveInt.optional(),
  })
  .superRefine((value, ctx) => {
    if (value.min_price !== undefined && value.max_price !== undefined && value.min_price > value.max_price) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["min_price"],
        message: "min_price cannot exceed max_price",
      });
    }
  });

export function buildListingsRouter(store: ListingStore): Router {
  const router = Router();

  router.get("/listings", async (req, res, next) => {
    try {
      const parsed = querySchema.parse(req.query);
      const snapshot = await store.getAll();
      const query: ListingsQuery = {
        minPrice: parsed.min_price,
        maxPrice: parsed.max_price,
        location: parsed.location,
        search: parsed.search,
        bedrooms: parsed.bedrooms,
        sort: parsed.sort as SortField | undefined,
        direction: parsed.direction as SortDirection | undefined,
        limit: parsed.limit ?? 20,
        offset: parsed.offset ?? 0,
      };

      const result = filterListings(snapshot.listings, query);
      res.json({
        ...result,
        scraped_at: snapshot.scraped_at,
        source: snapshot.source,
        filters: {
          min_price: query.minPrice,
          max_price: query.maxPrice,
          location: query.location,
          search: query.search,
          bedrooms: query.bedrooms,
          sort: query.sort,
          direction: query.direction,
        },
      });
    } catch (err) {
      next(err);
    }
  });

  router.get("/listings/:id", async (req, res, next) => {
    try {
      const snapshot = await store.getAll();
      const listing = snapshot.listings.find((l) => l.id === req.params.id);
      if (!listing) {
        res.status(404).json({ error: "listing_not_found" });
        return;
      }
      res.json({ listing });
    } catch (err) {
      next(err);
    }
  });

  return router;
}
