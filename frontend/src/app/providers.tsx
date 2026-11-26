"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useState } from "react";
import { X } from "lucide-react";
import { PreferencesProvider } from "@/features/commerce/preferences";

const ToastContext = createContext<(message: string) => void>(() => {});
export const useToast = () => useContext(ToastContext);

export default function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 10000 } } }));
  const [toast, setToast] = useState("");
  const notify = useCallback((message: string) => {
    setToast(message);
    setTimeout(() => setToast(current => current === message ? "" : current), 5000);
  }, []);
  return <QueryClientProvider client={client}><ToastContext.Provider value={notify}>
    <PreferencesProvider>{children}</PreferencesProvider>
    {toast && <div className="toast" role="status"><span>{toast}</span><button aria-label="Dismiss notification" onClick={() => setToast("")}><X size={16}/></button></div>}
  </ToastContext.Provider></QueryClientProvider>;
}
