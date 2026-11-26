import type { User } from "@/types";

export const apiBase = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1").replace(/\/$/, "");
let csrf = "";
export function setCsrf(value: string) { csrf = value; }

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET" && csrf) headers["X-CSRF-Token"] = csrf;
  let response: Response;
  try {
    response = await fetch(apiBase + path, { method, credentials: "include", headers,
      body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(20000), cache: "no-store" });
  } catch {
    throw new ApiError("The application service could not be reached. Try again shortly.", 0);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.errors?.map((item: { field: string; message: string }) => item.field + " " + item.message).join(". ");
    throw new ApiError(detail || (typeof data?.detail === "string" ? data.detail : "The request could not be completed."), response.status);
  }
  return data as T;
}

export async function getSession() {
  try { const user = await api<User>("/auth/me"); setCsrf(user.csrf); return user; }
  catch (error) { if (error instanceof ApiError && error.status === 401) { setCsrf(""); return null; } throw error; }
}

export async function download(path: string, name: string) {
  const response = await fetch(apiBase + path, { credentials: "include", signal: AbortSignal.timeout(20000) });
  if (!response.ok) throw new ApiError("The report could not be downloaded.", response.status);
  const object = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = object;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(object), 1000);
}
