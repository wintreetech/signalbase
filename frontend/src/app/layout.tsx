import type { Metadata } from "next";
import Providers from "./providers";
import "@fontsource-variable/manrope";
import "@fontsource-variable/bricolage-grotesque";
import "@/styles/globals.css";
import "@/styles/upgrade.css";

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_APP_URL || "http://localhost:3000"),
  title: { default: "Signalbase | AI Visibility Intelligence", template: "%s | Signalbase" },
  description: "Track how AI search platforms mention, recommend, and cite your brand.",
  icons: { icon: "/favicon.svg" },
  openGraph: { siteName: "Signalbase", type: "website" },
};
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en" suppressHydrationWarning><head><script dangerouslySetInnerHTML={{ __html: 'try{var p=JSON.parse(localStorage.getItem("signalbase.preferences")||"{}");document.documentElement.dataset.theme=["dark","light"].includes(p.theme)?p.theme:"system"}catch(e){}' }}/></head><body><Providers>{children}</Providers></body></html>;
}
