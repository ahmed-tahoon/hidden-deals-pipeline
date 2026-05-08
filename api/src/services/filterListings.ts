import type { Listing } from "../types.js";

export type SortField = "price" | "title" | "location" | "added_on";
export type SortDirection = "asc" | "desc";

export interface ListingsQuery {
  minPrice?: number;
  maxPrice?: number;
  location?: string;
  search?: string;
  bedrooms?: number;
  sort?: SortField;
  direction?: SortDirection;
  limit: number;
  offset: number;
}

export interface ListingsResult {
  total: number;
  count: number;
  offset: number;
  limit: number;
  listings: Listing[];
}

const SORT_ACCESSORS: Record<SortField, (l: Listing) => string | number | null> = {
  price: (l) => l.price,
  title: (l) => l.title.toLowerCase(),
  location: (l) => l.location.toLowerCase(),
  added_on: (l) => l.added_on ?? "",
};

export function filterListings(all: Listing[], query: ListingsQuery): ListingsResult {
  const needle = query.search?.trim().toLowerCase();
  const locationNeedle = query.location?.trim().toLowerCase();

  let filtered = all.filter((listing) => {
    if (query.minPrice !== undefined && (listing.price ?? -Infinity) < query.minPrice) return false;
    if (query.maxPrice !== undefined && (listing.price ?? Infinity) > query.maxPrice) return false;
    if (query.bedrooms !== undefined && listing.bedrooms !== query.bedrooms) return false;
    if (locationNeedle && !listing.location.toLowerCase().includes(locationNeedle)) return false;
    if (
      needle &&
      !`${listing.title} ${listing.location}`.toLowerCase().includes(needle)
    )
      return false;
    return true;
  });

  if (query.sort) {
    const accessor = SORT_ACCESSORS[query.sort];
    const factor = query.direction === "desc" ? -1 : 1;
    filtered = [...filtered].sort((a, b) => {
      const av = accessor(a);
      const bv = accessor(b);
      if (av === null || av === undefined) return 1;
      if (bv === null || bv === undefined) return -1;
      if (av < bv) return -1 * factor;
      if (av > bv) return 1 * factor;
      return 0;
    });
  }

  const total = filtered.length;
  const sliced = filtered.slice(query.offset, query.offset + query.limit);
  return {
    total,
    count: sliced.length,
    offset: query.offset,
    limit: query.limit,
    listings: sliced,
  };
}
