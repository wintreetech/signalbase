"use client";

import { createContext, useContext, useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronDown, Globe2, Laptop, Moon, Search, Sun } from "lucide-react";
import { api, getSession } from "@/services/api";
import type { User } from "@/types";

export type Theme = "system" | "light" | "dark";
export type Preference = { currency: string; theme: Theme; language: string };
const initial: Preference = { currency: "USD", theme: "system", language: "en" };
const preferenceContext = createContext({ ...initial, save: (value: Partial<Preference>) => Promise.resolve() as Promise<void> });
export const usePreferences = () => useContext(preferenceContext);

export const currencies: Record<string, string> = {
  USD: "US dollar", EUR: "Euro", GBP: "British pound", INR: "Indian rupee", AED: "UAE dirham", CAD: "Canadian dollar",
  AUD: "Australian dollar", SGD: "Singapore dollar", SAR: "Saudi riyal", CHF: "Swiss franc", JPY: "Japanese yen", NZD: "New Zealand dollar",
};
const key = "signalbase.preferences";
export const formatMoney = (minor: number, currency = "USD", digits = currency === "JPY" ? 0 : 2) =>
  new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: digits, minimumFractionDigits: 0 }).format(minor / 10 ** digits);

export function PreferencesProvider({ children }: { children: React.ReactNode }) {
  const [value, setValue] = useState<Preference>(initial);
  const session = useQuery({ queryKey: ["session"], queryFn: getSession, enabled: false });
  const client = useQueryClient();
  const knownUser = useRef<string | undefined>(undefined);
  const currentValue = useRef(initial);
  const saving = useRef(Promise.resolve());
  function store(next: Preference) {
    currentValue.current = next;
    setValue(next);
    window.localStorage.setItem(key, JSON.stringify(next));
    document.documentElement.dataset.theme = next.theme;
  }
  async function save(changes: Partial<Preference>) {
    const next = { ...currentValue.current, ...changes };
    store(next);
    if (session.data) {
      const userId = session.data.id;
      const request = saving.current.then(async () => {
        if (client.getQueryData<User>(["session"])?.id !== userId) return;
        await api("/account/preferences", "PUT", next);
        client.setQueryData<User>(["session"], previous => previous?.id === userId ? { ...previous, ...next } : previous);
      });
      saving.current = request.catch(() => {});
      await request;
    } else if (changes.currency) {
      window.localStorage.setItem("signalbase.currency-pending", changes.currency);
    }
  }
  useEffect(() => {
    try { const cached = JSON.parse(window.localStorage.getItem(key) || "{}"); store({ ...initial, ...cached }); }
    catch { /* Keep the server defaults if local preferences are unavailable. */ }
  }, []);
  useEffect(() => {
    const user = session.data;
    if (!user) { knownUser.current = undefined; return; }
    if (knownUser.current === user.id) return;
    knownUser.current = user.id;
    const pending = window.localStorage.getItem("signalbase.currency-pending");
    const next = { currency: pending || user.currency || "USD", theme: user.theme || "system", language: user.language || "en" };
    store(next);
    if (pending) {
      api("/account/preferences", "PUT", next).then(() => {
        if (window.localStorage.getItem("signalbase.currency-pending") === pending) window.localStorage.removeItem("signalbase.currency-pending");
        client.setQueryData<User>(["session"], previous => previous ? { ...previous, ...next } : previous);
      }).catch(() => {});
    }
  }, [session.data, client]);
  return <preferenceContext.Provider value={{ ...value, save }}>{children}</preferenceContext.Provider>;
}

export function CurrencyPicker({ compact = false }: { compact?: boolean }) {
  const { currency, save } = usePreferences();
  const root = useRef<HTMLDetailsElement>(null);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  return <details className={"currency-picker dropdown dropdown-end " + (compact ? "compact" : "")} ref={root}>
    <summary aria-label={"Display currency " + currency}><Globe2 size={16}/><span>{currency}</span><ChevronDown size={13}/></summary>
    <div className="currency-popover dropdown-content"><label><Search size={16}/><input aria-label="Search currencies" value={search} onChange={e => setSearch(e.target.value)} placeholder="Search currency"/></label>
      <div className="currency-options">{Object.entries(currencies).filter(([code, label]) => (code + " " + label).toLowerCase().includes(search.toLowerCase())).map(([code, label]) =>
        <button key={code} type="button" onClick={() => { setSearch(""); setError(""); save({ currency: code }).catch(() => setError("Saved in this browser. The account service is unavailable.")); root.current?.removeAttribute("open"); }}>
          <b>{code}</b><span>{label}</span>{code === currency && <Check size={15}/>}</button>)}</div>
    </div>{error && <span className="sr-only" role="status">{error}</span>}
  </details>;
}

export function ThemeToggle() {
  const { theme, save } = usePreferences();
  const Icon = theme === "dark" ? Moon : theme === "light" ? Sun : Laptop;
  const [error, setError] = useState(false);
  const next = theme === "system" ? "light" : theme === "light" ? "dark" : "system";
  return <button type="button" className="theme-toggle button button-ghost button-icon" aria-label={"Theme " + theme + ". Switch to " + next} title={"Theme " + theme}
    onClick={() => { setError(false); save({ theme: next }).catch(() => setError(true)); }}><Icon size={17}/>{error && <span className="sr-only">Theme saved in this browser.</span>}</button>;
}
