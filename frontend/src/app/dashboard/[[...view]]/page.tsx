import { notFound, redirect } from "next/navigation";
import { Overview, Responses } from "@/features/workspace/analytics";
import { Competitors, PromptDetails, Prompts, Topics } from "@/features/workspace/research";
import { Monitoring, Recommendations, Reports, WebsiteAudit } from "@/features/workspace/operations";
import { Projects } from "@/features/workspace/projects";
import { CreditWallet } from "@/features/commerce/workspace";
import { fundingAmount } from "@/features/commerce/amount";
import { Onboarding } from "@/features/commerce/onboarding";
import { Settings } from "@/features/workspace/settings";
import { Team } from "@/features/workspace/team";
import type { Platform } from "@/types";

const sections = { projects: Projects, prompts: Prompts, topics: Topics, competitors: Competitors,
  "website-audit": WebsiteAudit, recommendations: Recommendations, monitoring: Monitoring, reports: Reports, settings: Settings, team: Team };

export default async function Dashboard({ params, searchParams }: { params: Promise<{ view?: string[] }>; searchParams: Promise<{ amount?: string | string[]; fund?: string | string[] }> }) {
  const { view = [] } = await params;
  const [section = "overview", detail] = view;
  if (section === "prompts" && detail && view.length === 2) return <PromptDetails id={detail}/>;
  if (["subscription", "usage"].includes(section) && !detail) redirect("/dashboard/credits");
  if (section === "credits" && !detail) {
    const query = await searchParams;
    return <CreditWallet initialAmount={fundingAmount(query.amount)}/>;
  }
  if (section === "onboarding" && !detail) {
    const query = await searchParams;
    return <Onboarding fundingAmount={fundingAmount(query.fund)}/>;
  }
  if (section === "content-opportunities" && !detail) return <Recommendations opportunities/>;
  if (section === "responses" && view.length <= 2) return <Responses responseId={detail}/>;
  if (section === "platforms" && view.length <= 2 && (!detail || ["chatgpt", "claude", "gemini"].includes(detail))) return <Overview view={section} fixed={detail as Platform | undefined}/>;
  if (["overview", "visibility", "citations", "sentiment"].includes(section) && !detail) return <Overview view={section}/>;
  const Page = Object.hasOwn(sections, section) ? sections[section as keyof typeof sections] : undefined;
  if (!Page || detail) notFound();
  return <Page/>;
}
