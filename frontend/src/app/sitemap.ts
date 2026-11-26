import type { MetadataRoute } from "next";

export default function sitemap(): MetadataRoute.Sitemap {
  const base = (process.env.NEXT_PUBLIC_APP_URL || "http://localhost:3000").replace(/\/$/, "");
  return ["", "/features", "/how-it-works", "/ai-visibility", "/competitor-analysis", "/citation-tracking", "/geo-audit",
    "/prompt-research", "/agencies", "/businesses", "/enterprise", "/resources", "/pricing", "/tour", "/free-visibility-checker",
    "/contact", "/privacy", "/terms"].map(path => ({ url: base + path, changeFrequency: "monthly" }));
}
