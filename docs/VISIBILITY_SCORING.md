# Visibility and GEO scoring

Visibility v1 is calculated for a filtered cohort of valid responses under the same collection method. Response-level prominence is zero when the brand is absent, 0.5 when detected without a rank, and `1 / (1 + 0.1 × (position − 1))` when an ordered list supplies a position. The visibility score is 100 times the mean response prominence.

Detection rate is the share of valid answers with a brand detection. Positions are averaged over ranked detections. Top-three and recommendation rates use valid responses as the denominator. Share of voice uses one detection per tracked entity per response. Failed and unusable answers are excluded. With no valid observations, rate and score outputs are unavailable.

Citation rate uses valid answers and provider citations to the supported brand domain or its subdomains. If the cohort contains no provider citation evidence, the rate is unavailable. Text URLs are retained with distinct provenance. They are never counted as provider citations.

Historical visibility uses the intersection of prompt identity, prompt text, platform, model, country, language, and web search setting across reporting days. If there is no common cohort, the historical score is unavailable. Summary views report their sample size and cap calculation at the 5,000 most recent matches. Platform, topic, prompt, and competitor scores are computed independently from their applicable sampled responses.

Entity matching checks case-insensitive boundaries, aliases, and domains. Position inference requires a numbered sequence beginning at one. Sentiment and recommendation cues are automated heuristics. Authorized corrections and AI sentiment review preserve response excerpts. Treat short or ambiguous matches as signals requiring review.

GEO readiness geo-v1 sums weighted failed checks as a share of the weighted possible checks, then converts the remainder to a 0–100 scale. Critical, high, medium, low, and informational weights are 10, 6, 3, 1, and 0. The audit stores each failure's evidence and fix. An informational llms.txt result contributes zero to readiness. Audit readiness describes a bounded crawl.
