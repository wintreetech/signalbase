import Link from "next/link";
import { Activity, CircleDot, Compass, FileCheck2, Globe2, Link2, Radar, ScanLine, Search, Sparkles, Target } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ProductPreview } from "@/features/marketing/preview";

const features = [
  { icon: Radar, title: "AI visibility", text: "Measure where your brand appears and how prominently it’s recommended.", link: "/ai-visibility", color: "indigo" },
  { icon: Target, title: "Competitor intelligence", text: "Find the prompts where competitors appear and your brand is missing.", link: "/competitor-analysis", color: "teal" },
  { icon: Link2, title: "Citation tracking", text: "See the domains and specific pages AI answers use as evidence.", link: "/citation-tracking", color: "rose" },
  { icon: ScanLine, title: "GEO website audits", text: "Check public pages for accessibility, metadata, and structured data.", link: "/geo-audit", color: "amber" },
];
const faq = [
  ["What does AI visibility measure?", "Signalbase measures how often your brand appears in a defined sample of AI answers and how prominently it appears. Each view includes the sample size and collection method."],
  ["Which AI platforms are supported?", "Collect model replies from ChatGPT, Claude, and Gemini and consumer-interface observations from ChatGPT and Gemini when configured."],
  ["When are credits used?", "Approval is required for fresh paid collection. Reading stored observations, viewing dashboards, and downloading existing reports use zero credits."],
  ["How do I share findings with clients?", "Download PDF, Excel, or CSV reports. Workspace administrators can create and revoke expiring report links."],
];

export default function Home() {
  return <main>
    <section className="hero"><div className="site-width hero-grid"><div className="hero-copy">
      <span className="hero-label"><Activity size={15}/> AI visibility intelligence</span>
      <h1><span>Know how AI sees</span>{" "}<em>your brand.</em></h1>
      <p>Measure your presence in ChatGPT, Claude, and Gemini. Find who AI recommends and follow the sources behind each answer.</p>
      <div className="hero-actions"><Button asChild><Link href="/register">Start tracking your brand</Link></Button><Button asChild variant="secondary"><Link href="/tour">Take the product tour</Link></Button></div>
      <form action="/free-visibility-checker" className="hero-form"><label htmlFor="hero-website" className="sr-only">Website address</label><Globe2 size={19}/><input id="hero-website" name="website" placeholder="Enter your website" required/><Button type="submit" variant="secondary">Check your site</Button></form>
    </div><ProductPreview/></div></section>
    <div className="platform-band"><div className="site-width"><span>AI platforms you can track</span><b><CircleDot size={21}/> ChatGPT</b><b><Sparkles size={21}/> Claude</b><b><Compass size={21}/> Gemini</b></div></div>

    <section className="site-width marketing-section" id="capabilities"><div className="section-intro"><h2>See the evidence behind your visibility.</h2><p>Follow the journey from a customer’s question to a recommendation, citation, or content opportunity.</p></div>
      <div className="feature-grid">{features.map(({ icon: Icon, title, text, link, color }) => <Link className="feature-card" href={link} key={title}><span className={"feature-icon " + color}><Icon size={23}/></span><h3>{title}</h3><p>{text}</p></Link>)}</div>
    </section>
    <section className="marketing-band"><div className="site-width marketing-section split"><div className="section-intro"><span className="eyebrow">How it works</span><h2>Follow the question. Find the opportunity.</h2><p>Organize your research around the prompts real customers might ask.</p><Button asChild variant="secondary"><Link href="/how-it-works">See the workflow</Link></Button></div>
      <div className="workflow"><article><span><Search size={22}/></span><div><h3>Choose the right questions</h3><p>Build a prompt set around your audience, markets, and the decisions your customers make.</p></div></article>
      <article><span><Radar size={22}/></span><div><h3>Collect and compare answers</h3><p>Approve a credit estimate and see what each AI platform returns for your prompts.</p></div></article>
      <article><span><FileCheck2 size={22}/></span><div><h3>Review and share findings</h3><p>Inspect citations and competitor gaps, prioritize improvements, and share the evidence.</p></div></article></div></div></section>
    <section className="site-width marketing-section"><div className="use-cases"><article><span className="eyebrow">For in-house teams</span><h2>Know how AI describes your brand.</h2><p>Compare your market and give your content team a clear list of opportunities.</p><Button asChild variant="secondary"><Link href="/businesses">Explore brand solutions</Link></Button></article>
      <article><span className="eyebrow">For agencies</span><h2>Give clients a measurable view.</h2><p>Manage multiple brands and present the answers and sources behind each report.</p><Button asChild variant="secondary"><Link href="/agencies">Explore agency solutions</Link></Button></article></div></section>
    <section className="site-width marketing-section pricing-preview"><div><span className="eyebrow">Pay-as-you-go credits</span><h2>Fund the research you need.</h2><p>Estimate your credit usage and choose a one-time top-up for your workspace wallet.</p></div><Button asChild variant="secondary"><Link href="/pricing">View pricing</Link></Button></section>
    <section className="site-width marketing-section faq-section"><div className="section-intro"><h2>Frequently asked questions</h2></div><div>{faq.map(([question, answer]) => <details key={question}><summary>{question}</summary><p>{answer}</p></details>)}</div></section>
    <section className="site-width final-cta"><div><h2>Start measuring your AI visibility.</h2><p>Create a workspace and track the questions that matter to your business.</p></div><Button asChild><Link href="/register">Create a workspace</Link></Button></section>
  </main>;
}
