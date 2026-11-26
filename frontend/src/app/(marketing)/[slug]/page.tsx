import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Activity } from "lucide-react";
import { Button } from "@/components/ui/button";
import { pages } from "@/features/marketing/content";
import { Checker, ContactForm } from "@/features/marketing/forms";

type Props = { params: Promise<{ slug: string }>; searchParams: Promise<{ website?: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const page = Object.hasOwn(pages, slug) ? pages[slug as keyof typeof pages] : undefined;
  return { title: page?.label || (slug === "contact" ? "Contact" : "Free website audit"), description: page?.blurb };
}

export default async function MarketingPage({ params, searchParams }: Props) {
  const { slug } = await params;
  const page = Object.hasOwn(pages, slug) ? pages[slug as keyof typeof pages] : undefined;
  if (!page && slug !== "contact" && slug !== "free-visibility-checker") notFound();
  const isChecker = slug === "free-visibility-checker";
  const title = page?.title || (isChecker ? "Check your website’s AI readiness." : "Contact Signalbase.");
  const blurb = page?.blurb || (isChecker ? "Audit a small set of public pages for crawl accessibility and content signals." : "Tell us about your project or how we can help.");
  return <main className="site-width detail-page"><div className="detail-hero"><span className="eyebrow"><Activity size={15}/> {page?.label || (isChecker ? "FREE WEBSITE AUDIT" : "CONTACT")}</span><h1>{title}</h1><p>{blurb}</p></div>
    {isChecker ? <Checker website={(await searchParams).website || ""}/> : slug === "contact" ? <ContactForm/> :
      <div className="detail-grid">{page?.sections.map(([heading, text]) => <article className="feature-card" key={heading}><h2>{heading}</h2><p>{text}</p></article>)}</div>}
    {page && slug !== "privacy" && slug !== "terms" && <Button asChild className="detail-cta"><Link href="/register">Create a workspace</Link></Button>}
  </main>;
}
