import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
export function cn(...inputs: ClassValue[]) { return twMerge(clsx(inputs)); }
export const platformNames: Record<string, string> = { chatgpt: "ChatGPT", claude: "Claude", gemini: "Gemini" };
export const methodNames: Record<string, string> = { model_api: "Model API", consumer_interface: "Consumer interface" };
export const intents = ["informational", "commercial", "transactional", "comparison", "recommendation", "problem-solving", "local-discovery", "brand-specific"];
export const dateLabel = (value?: string | null) => value ? new Date(value).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) : "—";
export const dollars = (value?: number | null) => value == null ? "—" : value.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 6 });
export const human = (value: string) => value.replaceAll("_", " ").replaceAll("-", " ");
export function queryString(values: Record<string, string | number | boolean | null | undefined>) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) if (value != null && value !== "") params.set(key, String(value));
  return params.size ? "?" + params.toString() : "";
}
