"use client";
import { useQuery } from "@tanstack/react-query";
import { api, getSession } from "@/services/api";

export function useData<T>(path: string | null, interval?: number) {
  return useQuery<T>({ queryKey: [path], queryFn: () => api<T>(path!), enabled: !!path, refetchInterval: interval });
}
export const useSession = () => useQuery({ queryKey: ["session"], queryFn: getSession });
