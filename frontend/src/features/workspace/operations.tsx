"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { CalendarClock, FileDown, Globe2, ScanLine, Share2, Sparkles } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, DataTable, Dialog, Empty, ErrorMessage, Field, Heading, Loading } from "@/components/common";
import { Button } from "@/components/ui/button";
import { useData } from "@/hooks/use-data";
import { api, download } from "@/services/api";
import { dateLabel, dollars, human, methodNames, platformNames } from "@/lib/utils";
import type { Audit, Estimate, Finding, Job, Method, Report, Schedule, Usage } from "@/types";
import { AnalyticsFilters, NoProject } from "./analytics";
import { activeJobs, useAction, useWorkspace } from "./context";

function Findings({ items, after }: { items: Finding[]; after?: (item: Finding) => React.ReactNode }) {
  if (!items.length) return <Empty title="No findings in this view"/>;
  return <div className="findings">{items.map((item, i) => <article key={item.id || i}><div><Badge tone={["high", "critical"].includes(item.priority) ? "amber" : "purple"}>{item.priority}</Badge><span>{item.category}</span>{item.hypothesis && <Badge>Hypothesis</Badge>}</div>
    <h3>{item.title}</h3><p>{item.description}</p>{item.page && <p className="subtle wrap">{item.page}</p>}
    {item.platform && <p className="subtle">{platformNames[item.platform]} · {item.prompt}</p>}
    {item.evidence && <blockquote>{item.evidence}</blockquote>}
    <p><strong>Suggested change</strong> {item.suggestion}</p>
    {item.difficulty && <p className="subtle">Difficulty {human(item.difficulty)} · {item.benefit}</p>}
    {after?.(item)}</article>)}</div>;
}

function useJobs() {
  const { project } = useWorkspace();
  const query = useQueryClient();
  const jobs = useData<Job[]>(project ? "/jobs/" + project.id : null, 3500);
  const last = jobs.data?.map(job => job.id + job.status).join("|");
  useEffect(() => {
    if (!last || !project) return;
    for (const prefix of ["/audits/", "/recommendations/", "/prompts/", "/visibility/", "/competitors/", "/ai-responses/"]) {
      query.invalidateQueries({ predicate: item => typeof item.queryKey[0] === "string" && item.queryKey[0].startsWith(prefix + project.id) });
    }
  }, [last, query, project?.id]);
  return jobs;
}

export function WebsiteAudit() {
  const { project } = useWorkspace();
  const jobs = useJobs();
  const data = useData<Audit | null>(project ? "/audits/" + project.id : null);
  const start = useAction(() => api<Job>("/audits/" + project!.id, "POST"), "Website audit requested.");
  const active = jobs.data?.find(job => job.kind === "crawl" && activeJobs.has(job.status));
  const latest = jobs.data?.find(job => job.kind === "crawl");
  if (!project) return <NoProject/>;
  return <><Heading title="Website audit" text="Review public pages for technical accessibility, content, and structured data." action={project.role !== "viewer" &&
    <Button disabled={start.isPending || !!active} onClick={() => start.mutate()}><ScanLine size={17}/> {active ? "Audit in progress" : "Run website audit"}</Button>}/>
    <ErrorMessage error={start.error || data.error || (latest?.status === "failed" && latest.error)}/>
    {active && <Card><strong>Auditing {project.domain}</strong><progress max={100} value={active.progress}/><p>{active.progress}% · {human(active.status)}</p></Card>}
    {data.isPending ? <Loading/> : !data.data ? <Card><Empty title="No completed website audit" description="Start a crawl to inspect public page signals."/></Card> :
      <><div className="project-grid"><Card title="GEO readiness" icon={ScanLine}><div className="audit-score">{data.data.score}<small>/100</small></div><p className="subtle">{data.data.meta.scoring_version} · {dateLabel(data.data.created_at)}</p></Card>
      <Card title="Website signals" icon={Globe2}><p>{data.data.pages.length} pages sampled</p><p>{data.data.meta.sitemaps.length} sitemap references</p><p>llms.txt {data.data.meta.llms_txt ? "found" : "undiscovered"}</p></Card></div>
      <Card title="Audit findings"><Findings items={data.data.meta.issues}/></Card><Card title="Sampled pages"><DataTable rows={data.data.pages} columns={[
        { accessorKey: "url", header: "Page", cell: ({ row }) => <span className="wrap">{row.original.url}</span> },
        { accessorKey: "depth", header: "Depth" }, { accessorKey: "status", header: "HTTP" },
        { id: "evidence", header: "Extracted signals", cell: ({ row }) => <details><summary>Page details</summary><pre className="raw-json">{JSON.stringify(row.original.data, null, 2)}</pre></details> },
      ]}/></Card></>}
  </>;
}

export function Recommendations({ opportunities = false }: { opportunities?: boolean }) {
  const { project, run } = useWorkspace();
  const [status, setStatus] = useState("");
  const path = project ? "/recommendations/" + project.id : "";
  const data = useData<Finding[]>(path || null);
  const change = useAction(({ id, state }: { id: string; state: string }) => api(path + "/" + id, "PATCH", { status: state }), "Recommendation updated.");
  if (!project) return <NoProject/>;
  return <><Heading title={opportunities ? "Content opportunities" : "Recommendations"} text={opportunities ? "Find improvements connected to your website content and AI visibility gaps." : "Prioritize changes connected to audit findings and observed gaps."} action={project.role !== "viewer" &&
    <Button variant="secondary" onClick={() => run({ kind: "enrichment", purpose: "recommendations" })}><Sparkles size={16}/> Generate AI suggestions</Button>}/>
    <Card title="Recommended actions" action={<Field label="Status"><select value={status} onChange={e => setStatus(e.target.value)}><option value="">All statuses</option>{["open", "in progress", "completed", "dismissed"].map(value => <option key={value}>{value}</option>)}</select></Field>}>
      <ErrorMessage error={data.error || change.error}/>{data.isPending ? <Loading/> : <Findings items={(data.data || []).filter(item => (!status || item.status === status) && (!opportunities || /content|competitor|topic|citation|brand/i.test(item.category)))}
        after={item => project.role !== "viewer" && item.id ? <Field label="Recommendation status"><select value={item.status} onChange={e => change.mutate({ id: item.id!, state: e.target.value })}>{["open", "in progress", "completed", "dismissed"].map(value => <option key={value}>{value}</option>)}</select></Field> : <Badge>{item.status}</Badge>}/>}</Card>
  </>;
}

function ScheduleForm({ existing, onClose }: { existing?: Schedule | null; onClose: () => void }) {
  const { project } = useWorkspace();
  const [frequency, setFrequency] = useState(existing?.frequency || "weekly");
  const [zone, setZone] = useState(existing?.time_zone || Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
  const [hour, setHour] = useState(existing?.local_hour ?? 9);
  const [custom, setCustom] = useState(existing?.every_days || 7);
  const [method, setMethod] = useState<Method>(existing?.method || "model_api");
  const [approval, setApproval] = useState(false);
  const estimate = useAction(() => api<Estimate>("/projects/" + project!.id + "/estimates", "POST", {
    method, force_refresh: true, platforms: project!.platforms.filter(platform => method !== "consumer_interface" || platform !== "claude"),
  }));
  const save = useAction(() => api("/monitoring/" + project!.id, "PUT", { frequency, every_days: custom, time_zone: zone, local_hour: hour,
    enabled: true, estimate_id: estimate.data?.id, authorized: approval }), "Scheduled monitoring enabled.", onClose);
  return <Dialog title="Configure monitoring" onClose={onClose}><form className="form" onSubmit={event => { event.preventDefault(); estimate.mutate(); }}>
    <div className="form-grid"><Field label="Frequency"><select value={frequency} onChange={e => setFrequency(e.target.value)}>{["daily", "weekly", "monthly", "custom"].map(value => <option key={value}>{value}</option>)}</select></Field>
      <Field label="Local hour (0–23)"><input type="number" min={0} max={23} required value={hour} onChange={e => setHour(Number(e.target.value))}/></Field>
      <Field label="IANA time zone"><input required value={zone} onChange={e => setZone(e.target.value)}/></Field>
      <Field label="Collection method"><select value={method} onChange={e => { setMethod(e.target.value as Method); setApproval(false); estimate.reset(); }}><option value="model_api">Model API</option><option value="consumer_interface">Consumer interface</option></select></Field>
      {frequency === "custom" && <Field label="Run every N days"><input type="number" min={1} max={365} required value={custom} onChange={e => setCustom(Number(e.target.value))}/></Field>}</div>
    <ErrorMessage error={estimate.error || save.error || estimate.data?.reason}/>
    {!estimate.data && <Button disabled={estimate.isPending || !project!.platforms.some(platform => method !== "consumer_interface" || platform !== "claude")}>Estimate recurring cost</Button>}
    {estimate.data && <div className="quote"><div><span>{estimate.data.credits_enforced ? "Credits per run" : "Maximum approved per run"}</span><strong>{estimate.data.credits_enforced ? estimate.data.credits_required.toLocaleString() : dollars(estimate.data.ceiling_usd)}</strong></div><p>{estimate.data.executions} executions per scheduled run</p>
      <label className="check-label"><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" checked={approval} disabled={!estimate.data.ready} onChange={e => setApproval(e.target.checked)}/> I authorize recurring runs at this per-run estimate.</label>
      <Button type="button" disabled={!estimate.data.ready || !approval || save.isPending} onClick={() => save.mutate()}>Enable schedule</Button></div>}
  </form></Dialog>;
}

export function Monitoring() {
  const { project, run } = useWorkspace();
  const [form, setForm] = useState(false);
  const jobs = useJobs();
  const schedule = useData<{ schedule: Schedule | null; operator_enabled: boolean }>(project ? "/monitoring/" + project.id : null);
  const cancel = useAction((job: Job) => api("/jobs/" + project!.id + "/" + job.id + "/cancel", "POST"), "Cancellation requested.");
  const pause = useAction(() => api("/monitoring/" + project!.id, "PUT", { frequency: "weekly", enabled: false }), "Monitoring paused.");
  if (!project) return <NoProject/>;
  const row = schedule.data?.schedule;
  return <><Heading title="Monitoring" text="Manage recurring runs and inspect collection progress." action={project.role !== "viewer" && <Button onClick={() => run()}>Run analysis</Button>}/>
    <Card title="Recurring schedule" icon={CalendarClock}><ErrorMessage error={schedule.error || pause.error}/>
      {schedule.isPending ? <Loading/> : <div className="stack"><div><Badge tone={row?.enabled ? "green" : "neutral"}>{row?.enabled ? "Enabled" : "Paused"}</Badge></div>
        {row && <p>{human(row.frequency)} · {row.time_zone} · {String(row.local_hour).padStart(2, "0")}:00 · {methodNames[row.method]} · {row.credits_per_run ? row.credits_per_run + " credits" : dollars(row.ceiling_usd)} per run</p>}
        <p className="subtle">{!schedule.data?.operator_enabled ? "The operator has disabled scheduled monitoring." : row?.next_at ? "Next run " + new Date(row.next_at).toLocaleString() : "Set a frequency and approve recurring spending."}</p>
        <ErrorMessage error={row?.last_error}/>
        {project.role === "admin" && <div className="button-row"><Button variant="secondary" disabled={!schedule.data?.operator_enabled} onClick={() => setForm(true)}>{row ? "Edit schedule" : "Configure schedule"}</Button>
        {row?.enabled && <Button variant="ghost" disabled={pause.isPending} onClick={() => pause.mutate()}>Pause monitoring</Button>}</div>}</div>}
    </Card>
    <Card title="Run history"><ErrorMessage error={jobs.error || cancel.error}/>{jobs.isPending ? <Loading/> : <DataTable rows={jobs.data || []} empty="No runs yet" columns={[
      { accessorKey: "kind", header: "Run type", cell: ({ row }) => human(row.original.kind) },
      { accessorKey: "status", header: "Status", cell: ({ row }) => <Badge tone={row.original.status === "complete" ? "green" : activeJobs.has(row.original.status) ? "purple" : "amber"}>{row.original.status}</Badge> },
      { accessorKey: "progress", header: "Progress", cell: ({ row }) => row.original.progress + "%" },
      { accessorKey: "created_at", header: "Requested", cell: ({ row }) => dateLabel(row.original.created_at) },
      { id: "details", header: "Details", cell: ({ row }) => <div className="cell-stack">{row.original.error && <span>{row.original.error}</span>}{Object.keys(row.original.result).length > 0 && <details><summary>View result</summary><pre className="raw-json">{JSON.stringify(row.original.result, null, 2)}</pre></details>}</div> },
      { id: "actions", header: "", cell: ({ row }) => project.role !== "viewer" && activeJobs.has(row.original.status) && !row.original.cancel_requested ? <Button variant="ghost" size="small" onClick={() => cancel.mutate(row.original)}>Cancel</Button> : null },
    ]}/>}</Card>
    {form && <ScheduleForm existing={row} onClose={() => setForm(false)}/>}
  </>;
}

type ShareLink = { share_id: string; token: string; expires_at: string };

export function Reports() {
  const { project, filters, run } = useWorkspace();
  const jobs = useJobs();
  const [form, setForm] = useState(false);
  const [sharing, setSharing] = useState<Report>();
  const [share, setShare] = useState<ShareLink>();
  const path = project ? "/reports/" + project.id : "";
  const data = useData<Report[]>(path || null);
  const links = useData<{ id: string; created_at: string; expires_at: string }[]>(path && sharing ? path + "/" + sharing.id + "/shares" : null);
  const create = useAction((form: FormData) => api<Report>(path, "POST", {
    title: form.get("title"), method: filters.method, platform: filters.platform || null, start: filters.start || null, end: filters.end || null,
    summary_job_id: form.get("summary_job_id") || null, country: filters.country || null, language: filters.language || null,
    topic: filters.topic || null, prompt_id: filters.prompt_id || null, tag: filters.tag || null,
  }), "Report created.", () => setForm(false));
  const exportFile = useAction(({ report, format }: { report: Report; format: string }) => download(path + "/" + report.id + "/download/" + format, "signalbase-report." + format));
  const shareAction = useAction((report: Report) => api<ShareLink>(path + "/" + report.id + "/share", "POST"), "Report link created.", setShare);
  const revoke = useAction((id: string) => api(path + "/" + sharing!.id + "/share/" + id, "DELETE"), "Report link revoked.", () => setShare(undefined));
  if (!project) return <NoProject/>;
  const url = share ? window.location.origin + "/shared/" + share.token : "";
  return <><Heading title="Reports" text="Build and export reports from your recorded observations." action={project.role !== "viewer" && <div className="button-row">
    <Button variant="secondary" onClick={() => run({ kind: "enrichment", purpose: "summary" })}>Request AI summary</Button><Button onClick={() => setForm(true)}>Create report</Button></div>}/>
    <AnalyticsFilters drillDown/><Card title="Saved reports"><ErrorMessage error={data.error || exportFile.error}/>
      {data.isPending ? <Loading/> : <DataTable rows={data.data || []} empty="No reports created yet" columns={[
        { accessorKey: "title", header: "Report" }, { accessorKey: "created_at", header: "Created", cell: ({ row }) => dateLabel(row.original.created_at) },
        { id: "exports", header: "Download", cell: ({ row }) => <div className="button-row">{["pdf", "xlsx", "csv"].map(format =>
          <Button key={format} variant="secondary" size="small" disabled={exportFile.isPending} onClick={() => exportFile.mutate({ report: row.original, format })}><FileDown size={14}/>{format === "xlsx" ? "Excel" : format.toUpperCase()}</Button>)}</div> },
        { id: "share", header: "", cell: ({ row }) => project.role === "admin" ? <Button variant="ghost" size="small" onClick={() => { setShare(undefined); setSharing(row.original); }}><Share2 size={14}/> Share</Button> : null },
      ]}/>}</Card>
    {form && <Dialog title="Create report" onClose={() => setForm(false)}><form className="form" onSubmit={e => { e.preventDefault(); create.mutate(new FormData(e.currentTarget)); }}>
      <Field label="Report title"><input required name="title" maxLength={150} defaultValue={project.brand + " AI visibility report"}/></Field>
      <Field label="AI-assisted summary"><select name="summary_job_id"><option value="">No summary</option>{jobs.data?.filter(job => job.status === "complete" && job.result.purpose === "summary" && job.result.summary).map(job => <option key={job.id} value={job.id}>{dateLabel(job.created_at)} · {String(job.result.summary).slice(0, 60)}</option>)}</select></Field>
      <p>Snapshot the selected filters from stored observations.</p><ErrorMessage error={create.error}/><Button disabled={create.isPending}>Save report</Button></form></Dialog>}
    {sharing && <Dialog title="Share report" onClose={() => setSharing(undefined)}><div className="form"><p>Anyone with an active link can download {sharing.title} for seven days.</p>
      <ErrorMessage error={shareAction.error || revoke.error || links.error}/>{share ? <><Field label="Share link"><input readOnly value={url} onFocus={e => e.target.select()}/></Field>
        <Button asChild variant="secondary"><Link href={url} target="_blank">Open shared report</Link></Button></> :
        <Button disabled={shareAction.isPending} onClick={() => shareAction.mutate(sharing)}>Create share link</Button>}
      {!!links.data?.length && <DataTable rows={links.data} columns={[
        { accessorKey: "created_at", header: "Created", cell: ({ row }) => dateLabel(row.original.created_at) },
        { accessorKey: "expires_at", header: "Expires", cell: ({ row }) => dateLabel(row.original.expires_at) },
        { id: "revoke", header: "", cell: ({ row }) => <Button variant="secondary" size="small" disabled={revoke.isPending} onClick={() => revoke.mutate(row.original.id)}>Revoke</Button> },
      ]}/>}</div></Dialog>}
  </>;
}

export function UsageView() {
  const { organization } = useWorkspace();
  const data = useData<Usage>(organization?.role === "admin" ? "/usage/" + organization.id : null);
  const result = data.data;
  return <><Heading title="Usage" text="Review provider requests, budget reservations, and reported costs."/>
    {organization?.role !== "admin" ? <Card><Empty title="Workspace administrator access required"/></Card> :
      <><ErrorMessage error={data.error}/>{data.isPending ? <Loading/> : result && <>
        <div className="project-grid"><Card title="Today"><div className="audit-score">{dollars(result.daily_usd)}</div></Card>
          <Card title="This month"><div className="audit-score">{dollars(result.monthly_usd)}</div><p>Workspace limit {dollars(result.limit_usd)}</p></Card>
          <Card title="Provider requests"><div className="audit-score">{result.requests}</div><p>{result.failed} failed or uncertain</p></Card></div>
        <Card title="Provider totals"><DataTable rows={result.providers} columns={[{ accessorKey: "provider", header: "Provider" }, { accessorKey: "requests", header: "Executions this month" },
          { accessorKey: "month_usd", header: "Counted spend", cell: ({ row }) => dollars(row.original.month_usd) }]}/></Card>
        <Card title="Provider request activity">{result.trend?.length ? <ResponsiveContainer width="100%" height={235}><BarChart data={result.trend}>
          <CartesianGrid vertical={false} stroke="var(--line)"/><XAxis dataKey="date" tickFormatter={value => String(value).slice(5)} fontSize={11}/>
          <YAxis allowDecimals={false} fontSize={11}/><Tooltip/><Bar dataKey="requests" name="Provider requests" fill="var(--chart-primary)" radius={[4, 4, 0, 0]}/>
        </BarChart></ResponsiveContainer> : <Empty title="No provider requests in the last 30 days"/>}</Card>
        <Card title="Recent usage"><DataTable rows={result.items} columns={[
          { accessorKey: "provider", header: "Provider" }, { accessorKey: "endpoint", header: "Endpoint" }, { accessorKey: "status", header: "Status" },
          { accessorKey: "estimated_usd", header: "Reserved or estimated", cell: ({ row }) => dollars(row.original.estimated_usd) },
          { accessorKey: "actual_usd", header: "Provider-reported", cell: ({ row }) => dollars(row.original.actual_usd) },
          { accessorKey: "created_at", header: "Date", cell: ({ row }) => dateLabel(row.original.created_at) },
        ]}/></Card></>}</>}
  </>;
}
