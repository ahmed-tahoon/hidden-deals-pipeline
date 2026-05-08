export interface Listing {
  id: string;
  title: string;
  price: number | null;
  price_display: string;
  location: string;
  link: string;
  image: string | null;
  bedrooms: number | null;
  bathrooms: number | null;
  added_on: string | null;
  discount_label: string | null;
  source: string;
}

export interface ListingsFile {
  scraped_at: number;
  source: string;
  count: number;
  listings: Listing[];
}
