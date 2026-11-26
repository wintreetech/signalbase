"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { Activity, ArrowLeft, ShieldCheck } from "lucide-react";
import { Badge, Card, DataTable, Dialog, Empty, ErrorMessage, Field, Heading, Loading, Logo } from "@/components/common";
import { Button } from "@/components/ui/button";
import { useData, useSession } from "@/hooks/use-data";
import { dateLabel, dollars, human, platformNames, queryString } from "@/lib/utils";
import { api } from "@/services/api";
import { useAction } from "@/features/workspace/context";
import type { Platform } from "@/types";
import { commerceSections } from "@/features/commerce/admin";
import { ThemeToggle } from "@/features/commerce/preferences";
import { WorkspaceTour } from "@/features/guidance/tour";

export const adminSections = {
  overview: "Overview", users: "Users", organizations: "Organizations", projects: "Projects", integrations: "AI integrations",
  finance: "Financial overview", invoices: "Invoices", payments: "Payments", credits: "Credits", currencies: "Currencies", subscriptions: "Legacy subscriptions",
  "api-usage": "API usage", budgets: "Budgets", jobs: "Jobs", reports: "Reports", health: "System health", "audit-logs": "Audit logs",
  contact: "Contact inbox", settings: "Settings",
};
type Section = keyof typeof adminSections;
type Entry = Record<string, unknown> & { id: string; created_at?: string };
type Limit = { paid_enabled: boolean; scheduled_enabled: boolean; checker_enabled: boolean; dataforseo_enabled: boolean;
  openai_enabled: boolean; public_paid_enabled: boolean; daily_limit_usd: number; monthly_limit_usd: number };
type Integration = { effective: Limit; configured: { dataforseo: boolean; openai: boolean; smtp: boolean }; queue_mode: string };

export function AdminShell({ children }: { children: React.ReactNode }) {
  const user = useSession();
  const active = usePathname().split("/")[2] || "overview";
  if (user.error) return <main className="full-state"><ErrorMessage error={user.error}/></main>;
  if (user.isPending) return <main className="full-state"><Loading/></main>;
  if (!user.data?.super_admin) return <main className="full-state"><Empty title="Super administrator access required" action={<Button asChild><Link href={user.data ? "/dashboard" : "/login?next=/admin"}>{user.data ? "Back to workspace" : "Sign in"}</Link></Button>}/></main>;
  return <div className="workspace admin-shell"><aside className="sidebar"><div className="sidebar-header"><Logo href="/admin"/></div>
    <div className="workspace-name"><span className="workspace-mark"><ShieldCheck size={17}/></span><span><strong>Administration</strong><small>Operator workspace</small></span></div>
    <nav aria-label="Administration" className="nav-group">{Object.entries(adminSections).map(([slug, label]) => <Link className={active === slug ? "selected" : ""} key={slug} href={"/admin/" + slug}><Activity size={15}/>{label}</Link>)}</nav>
    <div className="sidebar-bottom"><Link href="/dashboard"><ArrowLeft size={17}/> Return to workspace</Link></div></aside>
    <div className="workspace-body"><header className="workspace-header"><div className="workspace-breadcrumb"><strong>Administration</strong><span>/</span>{adminSections[active as Section]}</div><div className="button-row"><WorkspaceTour operator/><ThemeToggle/><Badge tone="purple">Super administrator</Badge></div></header><main className="workspace-main">{children}</main></div>
  </div>;
}

const keys: Partial<Record<Section, [string, string][]>> = {
  users: [["name", "Name"], ["email", "Email"], ["verified", "Verified"], ["super_admin", "Super admin"], ["monthly_execution_limit", "Execution allowance"], ["suspended", "Suspended"]],
  organizations: [["name", "Organization"], ["tier", "Tier"], ["project_limit", "Project allowance"], ["monthly_execution_limit", "Execution allowance"], ["monthly_limit_usd", "Budget"], ["suspended", "Suspended"]],
  projects: [["name", "Project"], ["domain", "Domain"], ["country", "Country"], ["platforms", "Platforms"], ["created_at", "Created"]],
  jobs: [["kind", "Type"], ["status", "Status"], ["progress", "Progress"], ["error", "Error"], ["created_at", "Created"]],
  reports: [["title", "Report"], ["project_id", "Project ID"], ["created_at", "Created"]],
  "audit-logs": [["action", "Event"], ["actor_id", "Actor"], ["target", "Target"], ["details", "Evidence"], ["created_at", "Event time"]],
  "api-usage": [["provider", "Provider"], ["endpoint", "Endpoint"], ["status", "Status"], ["estimated_usd", "Estimate"], ["actual_usd", "Reported"], ["task_id", "Task ID"]],
  contact: [["name", "Name"], ["email", "Email"], ["message", "Message"], ["created_at", "Received"]],
};
function valueLabel(key: string, item: unknown): React.ReactNode {
  if (key.endsWith("_usd")) return dollars(typeof item === "number" ? item : null);
  if (key.endsWith("_at")) return dateLabel(typeof item === "string" ? item : null);
  if (item == null) return "—";
  if (typeof item === "boolean") return item ? "Yes" : "No";
  if (Array.isArray(item)) return item.map(value => platformNames[String(value)] || String(value)).join(", ");
  if (typeof item === "object") return <details><summary>View details</summary><pre className="raw-json">{JSON.stringify(item, null, 2)}</pre></details>;
  return String(item);
}

function PolicyForm({ section }: { section: Section }) {
  const data = useData<Integration>("/admin/settings");
  const [platform, setPlatform] = useState("chatgpt");
  const modelCheck = useAction(() => api<{ platform: string; models: unknown[] }>("/admin/integrations/dataforseo/models/" + platform, "POST"));
  const save = useAction((form: FormData) => api("/admin/settings", "PUT", {
    paid_enabled: form.has("paid_enabled"), scheduled_enabled: form.has("scheduled_enabled"), checker_enabled: form.has("checker_enabled"),
    public_paid_enabled: form.has("public_paid_enabled"),
    dataforseo_enabled: form.has("dataforseo_enabled"), openai_enabled: form.has("openai_enabled"),
    daily_limit_usd: Number(form.get("daily_limit_usd")), monthly_limit_usd: Number(form.get("monthly_limit_usd")),
  }), "Platform policy saved.");
  const current = data.data;
  const fallbacks = [["paid_enabled", "Allow approved paid requests"], ["scheduled_enabled", "Allow scheduled monitoring"],
    ["checker_enabled", "Enable public website audits"], ["public_paid_enabled", "Enable budgeted public ChatGPT samples"],
    ["dataforseo_enabled", "Enable DataForSEO"], ["openai_enabled", "Enable OpenAI"]] as const;
  return <><Heading title={adminSections[section]} text="Manage provider availability and platform spending ceilings."/><ErrorMessage error={data.error}/>
    {data.isPending ? <Loading/> : current && <><div className="project-grid">{Object.entries(current.configured).map(([name, enabled]) => <Card key={name} title={name === "dataforseo" ? "DataForSEO" : name === "openai" ? "OpenAI" : "SMTP"}><Badge tone={enabled ? "green" : "amber"}>{enabled ? "Configured" : "Configuration required"}</Badge></Card>)}</div>
    <Card title="Platform policy"><p className="subtle">Backend environment flags and ceilings set the maximum operating permissions.</p><form className="form" onSubmit={e => { e.preventDefault(); save.mutate(new FormData(e.currentTarget)); }}>
      {fallbacks.map(([key, label]) => <label className="check-label" key={key}><input className="checkbox checkbox-primary checkbox-sm" name={key} type="checkbox" defaultChecked={current.effective[key]}/>{label}</label>)}
      <div className="form-grid"><Field label="Global daily ceiling (USD)"><input required type="number" name="daily_limit_usd" min={0} step="0.000001" defaultValue={current.effective.daily_limit_usd}/></Field>
      <Field label="Global monthly ceiling (USD)"><input required type="number" name="monthly_limit_usd" min={0} step="0.000001" defaultValue={current.effective.monthly_limit_usd}/></Field></div>
      <ErrorMessage error={save.error}/><Button disabled={save.isPending}>Save platform policy</Button>
    </form></Card>
    {section === "integrations" && <Card title="DataForSEO model capability check"><p>Look up documented model metadata without submitting a prompt.</p>
      <div className="form"><Field label="AI platform"><select value={platform} onChange={e => { setPlatform(e.target.value); modelCheck.reset(); }}>{Object.entries(platformNames).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></Field>
        <Button variant="secondary" disabled={!current.configured.dataforseo || modelCheck.isPending} onClick={() => modelCheck.mutate()}>Check model availability</Button>
        <ErrorMessage error={modelCheck.error}/>{modelCheck.data && <pre className="raw-json">{JSON.stringify(modelCheck.data.models, null, 2)}</pre>}
      </div></Card>}</>}</>;
}

function Summary({ section }: { section: "overview" | "health" }) {
  const info = useData<Record<string, unknown>>("/admin/" + section, 15000);
  return <><Heading title={adminSections[section]} text={section === "health" ? "Database, queue, and active worker leases." : "Activity and consumption across all organizations."}/>
    <ErrorMessage error={info.error}/>{info.isPending ? <Loading/> : <div className="project-grid">{Object.entries(info.data || {}).filter(([, value]) => typeof value !== "object").map(([key, value]) =>
      <Card key={key} title={human(key)}><strong className="audit-score">{valueLabel(key, value)}</strong></Card>)}</div>}</>;
}

export function AdminView({ section }: { section: Section }) {
  const Commercial = Object.hasOwn(commerceSections, section) ? commerceSections[section as keyof typeof commerceSections] : undefined;
  if (Commercial) return <Commercial/>;
  if (section === "overview" || section === "health") return <Summary section={section}/>;
  if (["budgets", "integrations", "settings"].includes(section)) return <PolicyForm section={section}/>;
  return <AdminList section={section}/>;
}

function AdminList({ section }: { section: Section }) {
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [editing, setEditing] = useState<Entry>();
  const [suspending, setSuspending] = useState<Entry>();
  const [reconciling, setReconciling] = useState<Entry>();
  const data = useData<{ items: Entry[]; next_offset: number | null }>("/admin/" + section + queryString({ search, offset }));
  const org = useAction((form: FormData) => api("/admin/organizations/" + editing!.id, "PATCH", {
    tier: form.get("tier"), suspended: form.has("suspended"), project_limit: Number(form.get("project_limit")),
    monthly_execution_limit: Number(form.get("monthly_execution_limit")), monthly_limit_usd: form.get("monthly_limit_usd") === "" ? null : Number(form.get("monthly_limit_usd")),
    platform_access: form.getAll("platform_access"),
  }), "Organization policy updated.", () => setEditing(undefined));
  const user = useAction((form: FormData) => api("/admin/users/" + suspending!.id, "PATCH", {
    suspended: form.has("suspended"), monthly_execution_limit: form.get("allowance") === "" ? null : Number(form.get("allowance")),
  }), "Account policy updated.", () => setSuspending(undefined));
  const reconcile = useAction((form: FormData) => api("/admin/api-usage/" + reconciling!.id + "/reconcile", "PATCH", {
    actual_usd: Number(form.get("actual")), evidence: form.get("evidence"),
  }), "Usage reconciled.", () => setReconciling(undefined));
  return <><Heading title={adminSections[section]} text="Review platform records and operator activity."/>
    <Card><div className="filters"><Field label={"Search " + adminSections[section].toLowerCase()}><input value={search} onChange={e => { setSearch(e.target.value); setOffset(0); }} placeholder="Search records"/></Field></div>
    <ErrorMessage error={data.error}/>{data.isPending ? <Loading/> : <DataTable rows={data.data?.items || []} columns={[
      ...(keys[section] || []).map(([key, header]) => ({ id: key, header, cell: ({ row }: { row: { original: Entry } }) => valueLabel(key, row.original[key]) })),
      { id: "action", header: "", cell: ({ row }) => section === "organizations" ? <Button variant="secondary" size="small" onClick={() => setEditing(row.original)}>Manage</Button> :
        section === "users" && !row.original.super_admin ? <Button variant="secondary" size="small" onClick={() => setSuspending(row.original)}>Manage</Button> :
        section === "api-usage" && row.original.actual_usd == null && ["uncertain", "complete", "failed"].includes(String(row.original.status))
          ? <Button variant="secondary" size="small" onClick={() => setReconciling(row.original)}>Reconcile</Button> : null },
    ]}/>}
    <div className="button-row pagination">{offset > 0 && <Button variant="secondary" size="small" onClick={() => setOffset(Math.max(0, offset - 50))}>Previous</Button>}
    {data.data?.next_offset != null && <Button variant="secondary" size="small" onClick={() => setOffset(data.data!.next_offset!)}>Next</Button>}</div></Card>
    {editing && <Dialog title={"Policy for " + editing.name} onClose={() => setEditing(undefined)}><form className="form" onSubmit={e => { e.preventDefault(); org.mutate(new FormData(e.currentTarget)); }}>
      <Field label="Account tier"><select name="tier" defaultValue={String(editing.tier)}>{["free", "basic", "professional", "agency", "enterprise"].map(tier => <option key={tier}>{tier}</option>)}</select></Field>
      <div className="form-grid"><Field label="Project allowance"><input name="project_limit" type="number" min={0} required defaultValue={String(editing.project_limit)}/></Field>
      <Field label="Monthly executions"><input name="monthly_execution_limit" type="number" min={0} required defaultValue={String(editing.monthly_execution_limit)}/></Field></div>
      <Field label="Monthly USD ceiling"><input name="monthly_limit_usd" type="number" min={0} step="0.000001" defaultValue={editing.monthly_limit_usd == null ? "" : String(editing.monthly_limit_usd)}/></Field>
      <fieldset><legend>Platform access</legend><div className="checkbox-row">{Object.entries(platformNames).map(([key, name]) => <label className="check-label" key={key}><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" name="platform_access" value={key} defaultChecked={(editing.platform_access as Platform[])?.includes(key as Platform)}/>{name}</label>)}</div></fieldset>
      <label className="check-label"><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" name="suspended" defaultChecked={!!editing.suspended}/> Suspend organization</label>
      <ErrorMessage error={org.error}/><Button disabled={org.isPending}>Save policy</Button></form></Dialog>}
    {suspending && <Dialog title={"Account policy for " + suspending.email} onClose={() => setSuspending(undefined)}><form className="form" onSubmit={e => { e.preventDefault(); user.mutate(new FormData(e.currentTarget)); }}>
      <Field label="Monthly execution allowance" help="Leave blank to use the organization's allowance."><input name="allowance" type="number" min={0} max={1000000} defaultValue={suspending.monthly_execution_limit == null ? "" : String(suspending.monthly_execution_limit)}/></Field>
      <label className="check-label"><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" name="suspended" defaultChecked={!!suspending.suspended}/> Suspend account</label>
      <ErrorMessage error={user.error}/><Button disabled={user.isPending}>Save account policy</Button></form></Dialog>}
    {reconciling && <Dialog title="Reconcile provider cost" onClose={() => setReconciling(undefined)}><form className="form" onSubmit={e => { e.preventDefault(); reconcile.mutate(new FormData(e.currentTarget)); }}>
      <Field label="Confirmed cost in USD"><input name="actual" type="number" min={0} max={1000} step="0.000001" required/></Field>
      <Field label="Invoice or provider evidence"><textarea name="evidence" required minLength={8} maxLength={1000} rows={3}/></Field>
      <ErrorMessage error={reconcile.error}/><Button disabled={reconcile.isPending}>Save reconciliation</Button></form></Dialog>}
  </>;
}
