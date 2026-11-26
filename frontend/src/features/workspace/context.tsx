"use client";

import { createContext, useContext } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useToast } from "@/app/providers";
import type { Method, Organization, Platform, Project, User } from "@/types";

export type Filters = { method: Method; platform: Platform | ""; start: string; end: string; country: string; language: string; topic?: string; prompt_id?: string; tag?: string };
export type RunOption = { kind?: "analysis" | "enrichment" | "keywords" | "mentions"; promptId?: string; purpose?: string };
export type Workspace = {
  user: User; organizations: Organization[]; projects: Project[]; organization?: Organization; project?: Project;
  filters: Filters; setFilters: (filters: Filters) => void; selectProject: (id: string) => void; selectWorkspace: (id: string) => void;
  run: (option?: RunOption) => void;
};
export const WorkspaceContext = createContext<Workspace | null>(null);
export function useWorkspace() {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("Workspace provider is required.");
  return value;
}

export function rememberWorkspace(id: string) {
  try {
    window.localStorage.setItem("signalbase-workspace", id);
    window.localStorage.removeItem("signalbase-project");
  } catch {
    // The active workspace can still be used when browser storage is unavailable.
  }
}

export function useAction<T, V>(execute: (value: V) => Promise<T>, success?: string, done?: (value: T) => void) {
  const query = useQueryClient(), toast = useToast();
  return useMutation({
    mutationFn: execute,
    onSuccess: value => { query.invalidateQueries(); if (success) toast(success); done?.(value); },
  });
}
export const activeJobs = new Set(["queued", "running", "waiting"]);
