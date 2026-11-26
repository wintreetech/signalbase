"use client";

import Link from "next/link";
import { useEffect, useState, type ElementType } from "react";
import { Building2, ChevronDown, Compass, FileText, Layers, Link2, Megaphone, Menu, Radar, ScanLine, Search, Target, Users, X } from "lucide-react";
import { usePathname } from "next/navigation";
import { Logo } from "@/components/common";
import { Button } from "@/components/ui/button";
import { CurrencyPicker, ThemeToggle } from "@/features/commerce/preferences";

const menus: { label: string; items: [string, string, string, ElementType][] }[] = [
  { label: "Product", items: [["/ai-visibility", "AI visibility", "Measure how often AI answers surface your brand.", Radar], ["/competitor-analysis", "Competitor intelligence", "Compare the brands AI recommends.", Target], ["/citation-tracking", "Citation tracking", "Find the pages AI relies on.", Link2], ["/geo-audit", "GEO website audit", "Check how accessible your public content is.", ScanLine], ["/prompt-research", "Prompt research", "Build a query set around real buying decisions.", Search]] },
  { label: "Solutions", items: [["/businesses", "Brands", "Understand the answers your buyers see.", Megaphone], ["/agencies", "Agencies", "Track multiple brands and share the evidence.", Users], ["/enterprise", "Enterprise", "Manage access and research across teams.", Building2]] },
  { label: "Resources", items: [["/tour", "Product tour", "Explore every step from setup to reporting.", Compass], ["/resources", "Resources", "Learn how to interpret AI visibility.", FileText], ["/how-it-works", "How it works", "From website setup to your first run.", Compass], ["/free-visibility-checker", "Free website audit", "Check the public signals on your website.", Layers]] },
];

export function MarketingNav() {
  const pathname = usePathname();
  const [open, setOpen] = useState("");
  const [mobile, setMobile] = useState(false);
  useEffect(() => { setOpen(""); setMobile(false); }, [pathname]);
  useEffect(() => {
    const dismiss = (event: KeyboardEvent) => { if (event.key === "Escape") { setOpen(""); setMobile(false); } };
    document.addEventListener("keydown", dismiss);
    return () => document.removeEventListener("keydown", dismiss);
  }, []);
  return <header className="marketing-header"><div className="site-width site-nav">
    <Logo/>
    <Button type="button" variant="secondary" size="icon" className="marketing-mobile-toggle" aria-expanded={mobile} aria-controls="public-navigation" aria-label={mobile ? "Close main navigation" : "Open main navigation"} onClick={() => setMobile(!mobile)}>{mobile ? <X size={20}/> : <Menu size={20}/>}</Button>
    <nav id="public-navigation" className={mobile ? "marketing-nav mobile-open" : "marketing-nav"} aria-label="Main">
      {menus.map(({ label, items }) => <div className={open === label ? "menu-root dropdown dropdown-open" : "menu-root dropdown"} key={label}>
        <button type="button" aria-expanded={open === label} aria-controls={"menu-" + label} onClick={() => setOpen(open === label ? "" : label)}>{label}<ChevronDown size={14}/></button>
        {open === label && <div className="site-menu dropdown-content" id={"menu-" + label}>{items.map(([href, title, text, Icon]) =>
          <Link key={href} href={href}><span className="site-menu-icon"><Icon size={18}/></span><span><strong>{title}</strong><small>{text}</small></span></Link>)}</div>}
      </div>)}
      <Link href="/pricing">Pricing</Link>
      <Link className="nav-narrow-start" href="/register">Get started</Link>
    </nav>
    <div className="site-auth"><div className="public-preferences"><CurrencyPicker compact/><ThemeToggle/></div><Link className="nav-login" href="/login">Sign in</Link><Button asChild size="small"><Link href="/register">Get started</Link></Button></div>
  </div></header>;
}
