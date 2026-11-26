import { notFound } from "next/navigation";
import { AdminView } from "@/features/admin/admin";

const sections = ["overview", "users", "organizations", "projects", "integrations", "api-usage", "budgets", "jobs", "reports", "health", "audit-logs", "contact", "settings", "finance", "subscriptions", "invoices", "payments", "credits", "currencies"] as const;
type Section = typeof sections[number];
export default async function AdminPage({ params }: { params: Promise<{ section?: string[] }> }) {
  const { section = [] } = await params;
  const name = (section[0] || "overview") as Section;
  if (section.length > 1 || !sections.includes(name)) notFound();
  return <AdminView section={name}/>;
}
