export type Platform = "chatgpt" | "claude" | "gemini";
export type Method = "model_api" | "consumer_interface";
export type Role = "admin" | "member" | "viewer";
export type User = { id: string; email: string; name: string; verified: boolean; super_admin: boolean; csrf: string; welcome_tour_pending?: boolean; currency?: string; language?: string; theme?: "light" | "dark" | "system" };
export type Organization = { id: string; name: string; role: Role; tier: string; suspended: boolean; project_limit: number; monthly_execution_limit: number; monthly_limit_usd: number | null; platform_access: Platform[]; has_logo: boolean };
export type Project = {
  id: string; org_id: string; name: string; website: string; domain: string; brand: string; aliases: string[];
  industry: string; category: string; audience: string; products: string[]; country: string;
  language: string; platforms: Platform[]; role?: Role; monthly_limit_usd: number | null;
};
export type Prompt = {
  id: string; text: string; intent: string; tags: string[]; group_name: string; topic_id: string | null;
  branded: boolean; approved: boolean; active: boolean; created_at: string;
};
export type Topic = { id: string; name: string };
export type Competitor = { id: string; name: string; domain: string; aliases: string[]; approved: boolean };
export type Metrics = {
  score: number | null; detection_rate: number | null; citation_rate: number | null; average_position: number | null;
  top_three_rate: number | null; recommendation_rate: number | null; share_of_voice: number | null;
  mentions: number; detections: number; valid_responses: number; failed_responses: number; total_responses: number;
  unique_cited_domains: number; unique_cited_urls: number; sentiment: Record<string, number>;
};
export type Source = { domain: string; category: string; kind: "provider" | "text_url"; count: number; url?: string; title?: string; first_seen: string; last_seen: string; platforms: Platform[]; response_id?: string };
export type ResponseSummary = { id: string; prompt_text: string; platform: Platform; method: Method; model?: string; created_at: string; status: string };
export type Answer = ResponseSummary & {
  provider: string; country?: string; language?: string; web_search?: boolean; answer: string; citation_status: string;
  provider_time?: string; error?: string; topic_name?: string; scoring_version: string;
  entities: Record<string, { id: string; name: string; kind: string; evidence: string; position: number | null; recommended: boolean; sentiment: string; mentions: number }>;
  citations: { url: string; domain: string; title?: string; kind: string }[];
  collection?: { endpoint: string; task_id?: string; input_tokens?: number; output_tokens?: number; request_at?: string };
};
export type MetricRow = Metrics & { name: string; id?: string; domain?: string; trend?: (Metrics & { date: string })[] };
export type Analytics = {
  method: Method; provider: string; scoring_version: string; unranked_weight: number; last_updated: string | null;
  truncated: boolean; cohort_size: number; visibility_change: number | null; metrics: Metrics;
  platforms: MetricRow[]; prompts: MetricRow[]; topics: MetricRow[]; competitors: MetricRow[];
  trend: (Metrics & { date: string; citation_count: number })[];
  domains: Source[]; cited_pages: Source[]; gaps: { prompt: string; platform: Platform; response_id: string; competitors: string[] }[];
  wins: { prompt: string; platform: Platform; response_id: string; competitors: string[] }[];
  recent: ResponseSummary[];
};
export type Estimate = { id: string; kind: string; pricing_version: string; expires_at: string; ceiling_usd: number | null; credits_required: number; credits_enforced: boolean; executions: number; cached: number; ready: boolean; reason: string | null };
export type Job = { id: string; project_id: string; kind: string; status: string; progress: number; error: string | null; created_at: string; result: Record<string, unknown>; cancel_requested: boolean };
export type Finding = { id?: string; title: string; description: string; page?: string; evidence: string; severity?: string; priority: string; suggestion: string; category: string; difficulty?: string; benefit?: string; origin?: string; status?: string; hypothesis?: boolean; platform?: Platform; prompt?: string };
export type Audit = { id: string; created_at: string; score: number; website: string; meta: { issues: Finding[]; scoring_version: string; llms_txt: boolean; sitemaps: string[] }; pages: { id: string; url: string; status: number | null; depth: number; data: Record<string, unknown> }[] };
export type Report = { id: string; title: string; created_at: string };
export type Schedule = { frequency: string; every_days: number; time_zone: string; local_hour: number; method: Method; platforms: Platform[]; enabled: boolean; next_at: string | null; last_error: string | null; ceiling_usd: number | null; credits_per_run: number };
export type Usage = { daily_usd: number; monthly_usd: number; requests: number; failed: number; limit_usd: number | null; execution_limit: number; providers: { provider: string; requests: number; month_usd: number }[]; items: { id: string; provider: string; endpoint: string; status: string; estimated_usd: number; actual_usd: number | null; created_at: string }[]; trend: { date: string; requests: number; counted_usd: number }[] };
export type Member = { id: string; name: string; email: string; role: Role; projects: string[] };
export type Session = { id: string; created_at: string; expires_at: string; current: boolean };
