"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Copy, FileUp, Play, Plus, Sparkles, Tags, Target } from "lucide-react";
import { Badge, Card, DataTable, Dialog, Empty, ErrorMessage, Field, Heading, Loading } from "@/components/common";
import { Button } from "@/components/ui/button";
import { useData } from "@/hooks/use-data";
import { api } from "@/services/api";
import { dateLabel, human, intents, methodNames, platformNames, queryString } from "@/lib/utils";
import type { Analytics, Answer, Competitor, Prompt, Schedule, Topic } from "@/types";
import { AnalyticsFilters, CompetitiveCharts, MetricTable, NoProject, useAnalytics } from "./analytics";
import { useAction, useWorkspace } from "./context";

const comma = (value: FormDataEntryValue | null) => String(value || "").split(",").map(x => x.trim()).filter(Boolean);
function promptBody(row: Prompt) {
  const { text, intent, tags, group_name, topic_id, branded, approved, active } = row;
  return { text, intent, tags, group_name, topic_id, branded, approved, active };
}

function PromptEditor({ project, prompt, topics, onClose }: { project: string; prompt?: Prompt; topics: Topic[]; onClose: () => void }) {
  const action = useAction((form: FormData) => api("/prompts/" + project + (prompt ? "/" + prompt.id : ""), prompt ? "PUT" : "POST", {
    text: form.get("text"), intent: form.get("intent"), tags: comma(form.get("tags")), group_name: form.get("group_name"),
    topic_id: form.get("topic_id") || null, branded: form.has("branded"), approved: form.has("approved"), active: form.has("active"),
  }), prompt ? "Prompt updated." : "Prompt added.", onClose);
  return <Dialog title={prompt ? "Edit prompt" : "New prompt"} onClose={onClose}><form className="form" onSubmit={e => { e.preventDefault(); action.mutate(new FormData(e.currentTarget)); }}>
    <Field label="Prompt text"><textarea name="text" required minLength={3} maxLength={2000} rows={4} defaultValue={prompt?.text} placeholder="Which tools work best for…?"/></Field>
    <div className="form-grid"><Field label="Customer intent"><select name="intent" defaultValue={prompt?.intent || "informational"}>{intents.map(intent => <option key={intent} value={intent}>{human(intent)}</option>)}</select></Field>
    <Field label="Topic"><select name="topic_id" defaultValue={prompt?.topic_id || ""}><option value="">Unassigned</option>{topics.map(topic => <option key={topic.id} value={topic.id}>{topic.name}</option>)}</select></Field>
    <Field label="Group"><input name="group_name" defaultValue={prompt?.group_name} placeholder="Optional grouping"/></Field>
    <Field label="Tags"><input name="tags" defaultValue={prompt?.tags.join(", ")} placeholder="Separate with commas"/></Field></div>
    <div className="checkbox-row"><label className="check-label"><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" name="branded" defaultChecked={prompt?.branded}/> Branded prompt</label>
      <label className="check-label"><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" name="approved" defaultChecked={prompt?.approved}/> Approved to track</label>
      <label className="check-label"><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" name="active" defaultChecked={prompt?.active ?? true}/> Active</label></div>
    <ErrorMessage error={action.error}/><Button disabled={action.isPending}>Save prompt</Button></form></Dialog>;
}

export function Prompts() {
  const { project, run } = useWorkspace();
  const [query, setQuery] = useState({ search: "", status: "", intent: "", topic_id: "" });
  const [editor, setEditor] = useState<Prompt | "new">();
  const [remove, setRemove] = useState<Prompt>();
  const [importing, setImport] = useState(false);
  const [csv, setCsv] = useState("");
  const [selection, setSelection] = useState<string[]>([]);
  const [bulkArchive, confirmBulkArchive] = useState(false);
  useEffect(() => setSelection([]), [project?.id]);
  const path = project ? "/prompts/" + project.id : "";
  const prompts = useData<Prompt[]>(path ? path + queryString({ ...query, limit: 1000 }) : null);
  const topics = useData<Topic[]>(project ? "/topics/" + project.id : null);
  const analysis = useAnalytics();
  const suggested = useAction(() => api<Prompt[]>(path + "/suggest", "POST"), undefined, value => {
    if (!value.length) setNothing(true);
  });
  const [nothing, setNothing] = useState(false);
  const save = useAction(({ row, field }: { row: Prompt; field: "approved" | "active" }) =>
    api(path + "/" + row.id, "PUT", { ...promptBody(row), [field]: !row[field] }), "Prompt updated.");
  const copy = useAction((row: Prompt) => api(path + "/" + row.id + "/duplicate", "POST"), "Draft duplicated.");
  const drop = useAction((row: Prompt) => api(path + "/" + row.id, "DELETE"), "Prompt archived.", () => setRemove(undefined));
  const submitCsv = useAction((value: string) => api<{ imported: number }>(path + "/import", "POST", { csv: value }), "Prompts imported.", () => { setImport(false); setCsv(""); });
  const bulk = useAction((action: string) => api<{ updated: number }>(path + "/bulk", "POST", { ids: selection, action }), "Selected prompts updated.", () => { setSelection([]); confirmBulkArchive(false); });
  if (!project) return <><Heading title="Prompts" text="Track questions your customers ask AI platforms."/><NoProject/></>;
  const canWrite = project.role && project.role !== "viewer";
  return <><Heading title="Prompts" text="Review and approve discovery and brand-specific questions." action={canWrite && <div className="button-row"><Button variant="secondary" onClick={() => setImport(true)}><FileUp size={16}/> Import CSV</Button><Button onClick={() => setEditor("new")}><Plus size={16}/> New prompt</Button></div>}/>
    {canWrite && <Card className="research-band"><span className="feature-icon indigo"><Sparkles size={21}/></span><div><strong>Research prompts</strong><p>Generate drafts from your project category and public website evidence.</p></div><div className="button-row"><Button size="small" variant="secondary" disabled={suggested.isPending} onClick={() => { setNothing(false); suggested.mutate(); }}>Suggest prompts</Button><Button variant="secondary" size="small" onClick={() => run({ kind: "enrichment", purpose: "research" })}>AI-assisted research</Button></div></Card>}
    <ErrorMessage error={suggested.error || save.error || copy.error || bulk.error}/>{nothing && <div className="notice">No additional drafts were generated from the current project details.</div>}
    <Card><div className="filters"><Field label="Search prompts"><input placeholder="Search prompts" value={query.search} onChange={e => setQuery({ ...query, search: e.target.value })}/></Field>
      <Field label="Status"><select value={query.status} onChange={e => setQuery({ ...query, status: e.target.value })}><option value="">Any status</option><option value="draft">Draft</option><option value="approved">Approved</option><option value="paused">Paused</option></select></Field>
      <Field label="Intent"><select value={query.intent} onChange={e => setQuery({ ...query, intent: e.target.value })}><option value="">Any intent</option>{intents.map(intent => <option key={intent} value={intent}>{human(intent)}</option>)}</select></Field>
      <Field label="Topic"><select value={query.topic_id} onChange={e => setQuery({ ...query, topic_id: e.target.value })}><option value="">Any topic</option>{topics.data?.map(topic => <option key={topic.id} value={topic.id}>{topic.name}</option>)}</select></Field></div>
      {!!selection.length && <div className="button-row"><strong>{selection.length} selected</strong>
        <Button variant="secondary" size="small" disabled={bulk.isPending} onClick={() => bulk.mutate("approve")}>Approve selected</Button>
        <Button variant="secondary" size="small" disabled={bulk.isPending} onClick={() => bulk.mutate("pause")}>Pause selected</Button>
        <Button variant="secondary" size="small" disabled={bulk.isPending} onClick={() => bulk.mutate("resume")}>Resume selected</Button>
        <Button variant="ghost" size="small" onClick={() => confirmBulkArchive(true)}>Archive selected</Button>
        <Button variant="ghost" size="small" onClick={() => setSelection([])}>Clear selection</Button></div>}
      <ErrorMessage error={prompts.error}/>{prompts.isPending ? <Loading/> : <DataTable rows={prompts.data || []} empty="No prompts match this view" columns={[
        ...(canWrite ? [{ id: "selection", header: "Select", cell: ({ row }: { row: { original: Prompt } }) => <input className="checkbox checkbox-primary checkbox-sm" type="checkbox" aria-label={"Select " + row.original.text}
          checked={selection.includes(row.original.id)} onChange={event => setSelection(selected => event.target.checked && selected.length < 100
            ? [...selected, row.original.id] : selected.filter(id => id !== row.original.id))}/> }] : []),
        { accessorKey: "text", header: "Prompt", cell: ({ row }) => <div className="cell-stack"><Link className="text-link" href={"/dashboard/prompts/" + row.original.id}>{row.original.text}</Link><small>{row.original.branded ? "Branded" : "Discovery"}{row.original.group_name ? " · " + row.original.group_name : ""}{row.original.tags.length ? " · " + row.original.tags.join(", ") : ""}</small></div> },
        { accessorKey: "intent", header: "Intent", cell: ({ row }) => human(row.original.intent) },
        { accessorKey: "approved", header: "Status", cell: ({ row }) => <Badge tone={!row.original.active ? "amber" : row.original.approved ? "green" : "neutral"}>{!row.original.active ? "Paused" : row.original.approved ? "Approved" : "Draft"}</Badge> },
        { id: "actions", header: "Actions", cell: ({ row }) => canWrite ? <div className="button-row table-actions">
          {!row.original.approved && <Button size="small" variant="secondary" onClick={() => save.mutate({ row: row.original, field: "approved" })}>Approve</Button>}
          <Button size="small" variant="ghost" onClick={() => setEditor(row.original)}>Edit</Button>
          <Button size="small" variant="ghost" aria-label="Duplicate prompt" onClick={() => copy.mutate(row.original)}><Copy size={15}/></Button>
          <Button size="small" variant="ghost" onClick={() => save.mutate({ row: row.original, field: "active" })}>{row.original.active ? "Pause" : "Resume"}</Button>
          <Button size="small" variant="ghost" onClick={() => setRemove(row.original)}>Archive</Button>
          {row.original.approved && row.original.active && <Button size="small" variant="ghost" onClick={() => run({ promptId: row.original.id })}><Play size={14}/> Run</Button>}
        </div> : null },
      ]}/>}</Card>
    <AnalyticsFilters/><Card title="Historical prompt performance"><ErrorMessage error={analysis.error}/><MetricTable rows={analysis.data?.prompts || []} title="Prompt" empty="No measured prompts in this cohort"/></Card>
    {canWrite && <Card title="Provider research"><p>Request estimated AI search demand or mentions from DataForSEO. Results appear with their source on the monitoring job.</p><div className="button-row"><Button variant="secondary" onClick={() => run({ kind: "keywords" })}>Estimate demand research</Button><Button variant="secondary" onClick={() => run({ kind: "mentions" })}>Estimate brand mentions research</Button></div></Card>}
    {editor && <PromptEditor project={project.id} prompt={editor === "new" ? undefined : editor} topics={topics.data || []} onClose={() => setEditor(undefined)}/>}
    {remove && <Dialog title="Archive prompt" onClose={() => setRemove(undefined)}><p>Archive this prompt? Previously collected observations remain available.</p><ErrorMessage error={drop.error}/><Button variant="danger" disabled={drop.isPending} onClick={() => drop.mutate(remove)}>Archive prompt</Button></Dialog>}
    {bulkArchive && <Dialog title="Archive selected prompts" onClose={() => confirmBulkArchive(false)}><p>Archive {selection.length} prompts from this project? Stored answers remain available.</p>
      <ErrorMessage error={bulk.error}/><Button variant="danger" disabled={bulk.isPending} onClick={() => bulk.mutate("archive")}>Archive prompts</Button></Dialog>}
    {importing && <Dialog title="Import prompts from CSV" onClose={() => setImport(false)}><form className="form" onSubmit={e => { e.preventDefault(); submitCsv.mutate(csv); }}>
      <p>Use a text column. Optional columns include intent, group, tags separated by a vertical bar, and branded set to true or false.</p>
      <Field label="CSV file"><input type="file" accept=".csv,text/csv" onChange={async e => { const file = e.target.files?.[0]; if (file && file.size <= 200000) setCsv(await file.text()); else setCsv(""); }}/></Field>
      <Field label="CSV content"><textarea value={csv} onChange={e => setCsv(e.target.value)} maxLength={200000} placeholder={"text,intent\nWhich tools should I compare?,comparison"} rows={6}/></Field>
      <ErrorMessage error={submitCsv.error}/><Button disabled={!csv || submitCsv.isPending}>Import drafts</Button></form></Dialog>}
  </>;
}

export function PromptDetails({ id }: { id: string }) {
  const { project, filters, run } = useWorkspace();
  const query = queryString({ ...filters, prompt_id: id });
  const detail = useData<Prompt>(project ? "/prompts/" + project.id + "/" + id : null);
  const results = useData<{ items: Answer[] }>(project ? "/ai-responses/" + project.id + query : null);
  const history = useData<Analytics>(project ? "/visibility/" + project.id + query : null);
  const cadence = useData<{ schedule: Schedule | null }>(project ? "/monitoring/" + project.id : null);
  if (!project) return <NoProject/>;
  const prompt = detail.data;
  return <><Heading title="Prompt performance" text={prompt?.text || "Review the stored answers associated with a tracked prompt."} action={<div className="button-row">
    <Button asChild variant="secondary"><Link href="/dashboard/prompts">Back to prompts</Link></Button>
    {prompt?.approved && prompt.active && project.role !== "viewer" && <Button onClick={() => run({ promptId: id })}>Estimate fresh run</Button>}</div>}/>
    <ErrorMessage error={detail.error || results.error || history.error}/>{detail.isPending && <Loading/>}
    {prompt && <div className="data-summary"><Badge tone="purple">{human(prompt.intent)}</Badge><span>{prompt.active ? "Active" : "Paused"}</span>
      <span>Last observation {dateLabel(results.data?.items[0]?.created_at)}</span><span>Next scheduled project run {dateLabel(cadence.data?.schedule?.next_at)}</span></div>}
    <AnalyticsFilters/>
    <Card title="Historical performance"><MetricTable rows={(history.data?.trend || []).map(row => ({ ...row, name: row.date }))} title="Date" empty="No comparable observations for this prompt"/></Card>
    <Card title="Original answers"><DataTable rows={results.data?.items || []} empty="No collected answers for this prompt" columns={[
      { accessorKey: "platform", header: "Platform", cell: ({ row }) => platformNames[row.original.platform] },
      { accessorKey: "method", header: "Method", cell: ({ row }) => methodNames[row.original.method] },
      { accessorKey: "created_at", header: "Observed", cell: ({ row }) => dateLabel(row.original.created_at) },
      { id: "entities", header: "Entities and position", cell: ({ row }) => Object.values(row.original.entities).map(item => item.name + (item.position ? " #" + item.position : "")).join(", ") || "—" },
      { id: "sources", header: "Provider citations", cell: ({ row }) => row.original.citations.filter(item => item.kind === "provider").length },
      { id: "answer", header: "Answer", cell: ({ row }) => <Link className="text-link" href={"/dashboard/responses/" + row.original.id}>Open answer</Link> },
    ]}/></Card>
  </>;
}

export function Topics() {
  const { project } = useWorkspace();
  const [editing, setEditing] = useState<Topic | "new">();
  const [removing, setRemoving] = useState<Topic>();
  const path = project ? "/topics/" + project.id : "";
  const data = useData<Topic[]>(path || null);
  const analytics = useAnalytics();
  const save = useAction((name: string) => api(editing !== "new" && editing ? path + "/" + editing.id : path,
    editing === "new" ? "POST" : "PUT", { name }), "Topic saved.", () => setEditing(undefined));
  const drop = useAction((item: Topic) => api(path + "/" + item.id, "DELETE"), "Topic removed.", () => setRemoving(undefined));
  if (!project) return <NoProject/>;
  const canWrite = project.role && project.role !== "viewer";
  return <><Heading title="Topics" text="Group prompts by product, use case, or customer need." action={canWrite && <Button onClick={() => setEditing("new")}><Plus size={16}/> New topic</Button>}/>
    <Card title="Topic groups" icon={Tags}><ErrorMessage error={data.error}/><DataTable rows={data.data || []} empty="No topic groups yet" columns={[
      { accessorKey: "name", header: "Name" },
      { id: "actions", header: "", cell: ({ row }) => canWrite && <div className="button-row"><Button variant="ghost" size="small" onClick={() => setEditing(row.original)}>Rename</Button><Button variant="ghost" size="small" onClick={() => setRemoving(row.original)}>Remove</Button></div> },
    ]}/></Card><AnalyticsFilters/><Card title="Topic performance"><ErrorMessage error={analytics.error}/><MetricTable rows={analytics.data?.topics || []} title="Topic"/></Card>
    {editing && <Dialog title={editing === "new" ? "New topic" : "Rename topic"} onClose={() => setEditing(undefined)}><form className="form" onSubmit={e => { e.preventDefault(); save.mutate(String(new FormData(e.currentTarget).get("name"))); }}>
      <Field label="Topic name"><input name="name" required maxLength={120} defaultValue={editing === "new" ? "" : editing.name}/></Field><ErrorMessage error={save.error}/><Button disabled={save.isPending}>Save topic</Button></form></Dialog>}
    {removing && <Dialog title="Remove topic" onClose={() => setRemoving(undefined)}><p>Remove {removing.name} from active prompt grouping?</p><ErrorMessage error={drop.error}/><Button variant="danger" onClick={() => drop.mutate(removing)} disabled={drop.isPending}>Remove topic</Button></Dialog>}
  </>;
}

export function Competitors() {
  const { project, run } = useWorkspace();
  const [editing, setEditing] = useState<Competitor | "new">();
  const [removing, setRemoving] = useState<Competitor>();
  const path = project ? "/competitors/" + project.id : "";
  const data = useData<Competitor[]>(path || null);
  const result = useAnalytics();
  const save = useAction((form: FormData) => api(editing && editing !== "new" ? path + "/" + editing.id : path, editing === "new" ? "POST" : "PUT", {
    name: form.get("name"), domain: form.get("domain"), aliases: comma(form.get("aliases")), approved: form.has("approved"),
  }), "Competitor saved.", () => setEditing(undefined));
  const accept = useAction(({ id, ...item }: Competitor) => api(path + "/" + id, "PUT", { ...item, approved: true }), "Competitor approved.");
  const remove = useAction((item: Competitor) => api(path + "/" + item.id, "DELETE"), "Competitor removed.", () => setRemoving(undefined));
  if (!project) return <NoProject/>;
  const canWrite = project.role && project.role !== "viewer";
  return <><Heading title="Competitors" text="Compare your brand with the companies customers evaluate alongside it." action={canWrite && <div className="button-row">
    <Button variant="secondary" onClick={() => run({ kind: "enrichment", purpose: "research" })}><Sparkles size={16}/> Discover competitors</Button><Button onClick={() => setEditing("new")}><Plus size={16}/> Add competitor</Button></div>}/>
    <Card title="Tracked competitors" icon={Target}><ErrorMessage error={data.error || accept.error}/><DataTable rows={data.data || []} empty="No competitors added yet" columns={[
      { accessorKey: "name", header: "Brand" }, { accessorKey: "domain", header: "Domain" },
      { accessorKey: "approved", header: "Status", cell: ({ row }) => <Badge tone={row.original.approved ? "green" : "amber"}>{row.original.approved ? "Tracked" : "Suggestion"}</Badge> },
      { id: "actions", header: "", cell: ({ row }) => canWrite ? <div className="button-row">{!row.original.approved && <Button variant="secondary" size="small" onClick={() => accept.mutate(row.original)}>Approve</Button>}
        <Button variant="ghost" size="small" onClick={() => setEditing(row.original)}>Edit</Button><Button variant="ghost" size="small" onClick={() => setRemoving(row.original)}>Remove</Button></div> : null },
    ]}/></Card>
    <AnalyticsFilters/><Card title="Competitor visibility"><ErrorMessage error={result.error}/><MetricTable rows={result.data?.competitors || []} title="Competitor"/></Card>
    {result.data && <CompetitiveCharts data={result.data} brand={project.brand}/>}
    <Card title="Observed competitor gaps"><DataTable rows={result.data?.gaps || []} empty="No competitor gaps in this cohort" columns={[
      { accessorKey: "prompt", header: "Prompt", cell: ({ row }) => <Link className="text-link" href={"/dashboard/responses/" + row.original.response_id}>{row.original.prompt}</Link> },
      { accessorKey: "platform", header: "Platform", cell: ({ row }) => platformNames[row.original.platform] },
      { accessorKey: "competitors", header: "Competitors mentioned", cell: ({ row }) => row.original.competitors.join(", ") },
    ]}/></Card>
    <Card title="Prompts where your brand ranks higher"><DataTable rows={result.data?.wins || []} empty="No comparative ranks in this cohort" columns={[
      { accessorKey: "prompt", header: "Prompt", cell: ({ row }) => <Link className="text-link" href={"/dashboard/responses/" + row.original.response_id}>{row.original.prompt}</Link> },
      { accessorKey: "platform", header: "Platform", cell: ({ row }) => platformNames[row.original.platform] },
      { accessorKey: "competitors", header: "Competitors below brand", cell: ({ row }) => row.original.competitors.join(", ") },
    ]}/></Card>
    {editing && <Dialog title={editing === "new" ? "Add competitor" : "Edit competitor"} onClose={() => setEditing(undefined)}><form className="form" onSubmit={e => { e.preventDefault(); save.mutate(new FormData(e.currentTarget)); }}>
      <Field label="Brand name"><input name="name" required maxLength={120} defaultValue={editing === "new" ? "" : editing.name}/></Field>
      <Field label="Website domain"><input name="domain" placeholder="example.com" defaultValue={editing === "new" ? "" : editing.domain}/></Field>
      <Field label="Aliases"><input name="aliases" placeholder="Separate with commas" defaultValue={editing === "new" ? "" : editing.aliases.join(", ")}/></Field>
      <label className="check-label"><input className="checkbox checkbox-primary checkbox-sm" name="approved" type="checkbox" defaultChecked={editing === "new" || editing.approved}/> Track this competitor</label>
      <ErrorMessage error={save.error}/><Button disabled={save.isPending}>Save competitor</Button></form></Dialog>}
    {removing && <Dialog title="Remove competitor" onClose={() => setRemoving(undefined)}><p>Remove {removing.name} from the tracked competitor set?</p><ErrorMessage error={remove.error}/><Button variant="danger" onClick={() => remove.mutate(removing)} disabled={remove.isPending}>Remove competitor</Button></Dialog>}
  </>;
}
