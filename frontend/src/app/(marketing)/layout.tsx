import Link from "next/link";
import { Logo } from "@/components/common";
import { Button } from "@/components/ui/button";
import { MarketingNav } from "@/features/marketing/navigation";

export default function MarketingLayout({ children }: { children: React.ReactNode }) {
  return <div className="marketing"><MarketingNav/>{children}<footer className="site-footer"><div className="site-width">
    <div className="footer-grid"><div><Logo/><p>AI visibility, grounded in evidence.</p></div>
      <div><strong>Product</strong><Link href="/ai-visibility">AI visibility</Link><Link href="/competitor-analysis">Competitor analysis</Link><Link href="/citation-tracking">Citation tracking</Link><Link href="/geo-audit">GEO audit</Link></div>
      <div><strong>Solutions</strong><Link href="/agencies">Agencies</Link><Link href="/businesses">Businesses</Link><Link href="/enterprise">Enterprise</Link><Link href="/pricing">Pricing</Link></div>
      <div><strong>Resources</strong><Link href="/tour">Product tour</Link><Link href="/resources">Resources</Link><Link href="/free-visibility-checker">Free website audit</Link><Link href="/contact">Contact</Link><Link href="/privacy">Privacy</Link><Link href="/terms">Terms</Link></div>
    </div><div className="footer-bottom"><span>Signalbase</span><span>ChatGPT · Claude · Gemini</span></div>
  </div></footer></div>;
}
