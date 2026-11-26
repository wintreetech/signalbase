"use client";

import Link from "next/link";
import { useState } from "react";
import { Activity, BarChart3, CalendarDays, CircleDot, Flag, Globe2, Layers, Link2, MessageCircle, Radar, Search, Target, TrendingUp } from "lucide-react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, DataTable, Dialog, Empty, ErrorMessage, Field, Heading, Loading } from "@/components/common";
import { Button } from "@/components/ui/button";
import { useData } from "@/hooks/use-data";
import { api } from "@/services/api";
import { dateLabel, human, methodNames, platformNames, queryString } from "@/lib/utils";
import type { Analytics as AnalyticsData, Answer, Method, MetricRow, Platform, Prompt, Source, Topic } from "@/types";
import { useAction, useWorkspace } from "./context";

const viewLabels: Record<string, [string, string]> = {
  overview: ["Overview", "Track how AI answers mention, recommend, and cite your brand."],
  visibility: ["AI visibility", "Explore the evidence and cohorts behind your sampled AI visibility."],
  platforms: ["AI platforms", "Compare answers and visibility by AI platform and collection method."],
  citations: ["Citations", "Explore cited domains and pages extracted from collected answers."],
  sentiment: ["Sentiment", "Review automated assessments backed by excerpts from AI answers."],
};
const fmt = (value: number | null | undefined, suffix = "") => value == null ? "—" : Number(value.toFixed(2)) + suffix;

export function AnalyticsFilters({ fixed, drillDown = false }: { fixed?: Platform; drillDown?: boolean }) {
  const { project, filters, setFilters } = useWorkspace();
  const topics = useData<Topic[]>(project && drillDown ? "/topics/" + project.id : null);
  const prompts = useData<Prompt[]>(project && drillDown ? "/prompts/" + project.id + "?limit=1000" : null);
  const tags = Array.from(new Set(prompts.data?.flatMap(prompt => prompt.tags) || [])).sort();
  return <div className="filters">
    {!fixed && <Field label="Platform"><select value={filters.platform === "claude" && filters.method === "consumer_interface" ? "" : filters.platform}
      onChange={e => setFilters({ ...filters, platform: e.target.value as Platform | "" })}>
      <option value="">All available platforms</option>{(project?.platforms || []).filter(x => x !== "claude" || filters.method !== "consumer_interface").map(x => <option key={x} value={x}>{platformNames[x]}</option>)}</select></Field>}
    <Field label="Collection method"><select value={fixed === "claude" ? "model_api" : filters.method}
      onChange={e => setFilters({ ...filters, method: e.target.value as Method, platform: filters.platform === "claude" ? "" : filters.platform, country: "" })}>
      <option value="model_api">Model API</option>{fixed !== "claude" && <option value="consumer_interface">Consumer interface</option>}</select></Field>
    <Field label="Date from"><input type="date" value={filters.start} onChange={e => setFilters({ ...filters, start: e.target.value })}/></Field>
    <Field label="Date to"><input type="date" value={filters.end} onChange={e => setFilters({ ...filters, end: e.target.value })}/></Field>
    <Field label="Country"><input placeholder="Any country" disabled={filters.method === "model_api" || fixed === "claude"} value={filters.method === "model_api" || fixed === "claude" ? "" : filters.country}
      onChange={e => setFilters({ ...filters, country: e.target.value })}/></Field>
    <Field label="Language"><input placeholder="Any language" value={filters.language} onChange={e => setFilters({ ...filters, language: e.target.value })}/></Field>
    {drillDown && <><Field label="Topic"><select value={filters.topic || ""} onChange={e => setFilters({ ...filters, topic: e.target.value })}><option value="">All topics</option>
      {topics.data?.map(item => <option key={item.id}>{item.name}</option>)}</select></Field>
      <Field label="Tag"><select value={filters.tag || ""} onChange={e => setFilters({ ...filters, tag: e.target.value })}><option value="">All tags</option>{tags.map(tag => <option key={tag}>{tag}</option>)}</select></Field>
      <Field label="Prompt"><select value={filters.prompt_id || ""} onChange={e => setFilters({ ...filters, prompt_id: e.target.value })}><option value="">All prompts</option>
        {prompts.data?.map(prompt => <option value={prompt.id} key={prompt.id}>{prompt.text}</option>)}</select></Field></>}
  </div>;
}

export function useAnalytics(fixed?: Platform) {
  const { project, filters } = useWorkspace();
  const method = fixed === "claude" ? "model_api" : filters.method;
  const platform = fixed || (method === "consumer_interface" && filters.platform === "claude" ? "" : filters.platform);
  const query = queryString({ ...filters, platform, method, country: method === "model_api" ? "" : filters.country });
  return useData<AnalyticsData>(project ? "/visibility/" + project.id + query : null);
}

export function NoProject() {
  return <Card><Empty title="Select or create a project" description="Your project holds your prompts, answers, and website audit results."
    action={<Button asChild><Link href="/dashboard/projects">Go to projects</Link></Button>}/></Card>;
}

const metrics = [
  ["Visibility score", "score", Radar, "", "indigo"], ["Brand mentions", "mentions", MessageCircle, "", "teal"],
  ["Detection rate", "detection_rate", Target, "%", "teal"], ["Citation rate", "citation_rate", Link2, "%", "rose"],
  ["Average position", "average_position", Flag, "", "amber"], ["Share of voice", "share_of_voice", Globe2, "%", "indigo"],
  ["Cited domains", "unique_cited_domains", Layers, "", "amber"], ["Valid responses", "valid_responses", BarChart3, "", "rose"],
] as const;

export function KPI({ data, compact = false }: { data?: AnalyticsData; compact?: boolean }) {
  return <div className="kpi-grid metric-panel">{metrics.slice(0, compact ? 4 : undefined).map(([label, key, Icon, suffix, color]) => {
    const series = (data?.trend || []).filter(point => point.valid_responses > 0).map(point => point[key]).filter((value): value is number => value != null);
    const floor = series.length > 1 ? Math.min(...series) : 0;
    const extent = series.length > 1 ? Math.max(...series) - floor : 0;
    const points = series.map((value, index) => (3 + (94 * index) / Math.max(1, series.length - 1)) + "," + (extent ? 30 - 26 * (value - floor) / extent : 17)).join(" ");
    return <article key={key} className={"kpi metric-" + color}><div><Icon size={16}/><span>{label}</span></div>
      <strong>{fmt(data?.metrics[key], suffix)}{key === "score" && data?.metrics.score != null && <small>/100</small>}</strong>
      {series.length > 1 && <svg className="metric-spark" viewBox="0 0 100 34" aria-label={label + " trend"} role="img"><polyline points={points} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke"/></svg>}
    </article>;
  })}</div>;
}

export function MetricTable({ rows, title, empty }: { rows: MetricRow[]; title: string; empty?: string }) {
  return <DataTable rows={rows} empty={empty} columns={[
    { accessorKey: "name", header: title, cell: ({ row }) => <strong>{platformNames[row.original.name] || row.original.name}</strong> },
    { accessorKey: "score", header: "Visibility", cell: ({ row }) => fmt(row.original.score) },
    { accessorKey: "detection_rate", header: "Detection", cell: ({ row }) => fmt(row.original.detection_rate, "%") },
    { accessorKey: "average_position", header: "Position", cell: ({ row }) => fmt(row.original.average_position) },
    { accessorKey: "recommendation_rate", header: "Recommended", cell: ({ row }) => fmt(row.original.recommendation_rate, "%") },
    { accessorKey: "share_of_voice", header: "Share of voice", cell: ({ row }) => fmt(row.original.share_of_voice, "%") },
    { accessorKey: "citation_rate", header: "Cited", cell: ({ row }) => fmt(row.original.citation_rate, "%") },
    { accessorKey: "valid_responses", header: "Valid answers" },
  ]}/>;
}

function Sources({ rows, pages }: { rows: Source[]; pages?: boolean }) {
  return <DataTable rows={rows} empty="No sources for these filters" columns={[
    { id: "source", header: pages ? "Page" : "Domain", cell: ({ row }) => row.original.url
      ? <a className="text-link source-link" href={row.original.url} target="_blank" rel="noreferrer">{row.original.title || row.original.url}</a> : <strong>{row.original.domain}</strong> },
    { accessorKey: "category", header: "Ownership", cell: ({ row }) => <Badge>{human(row.original.category)}</Badge> },
    { accessorKey: "kind", header: "Evidence", cell: ({ row }) => row.original.kind === "provider" ? "Provider citation" : "Text URL" },
    { accessorKey: "count", header: "Occurrences" }, { accessorKey: "first_seen", header: "First seen", cell: ({ row }) => dateLabel(row.original.first_seen) },
    { accessorKey: "last_seen", header: "Last seen", cell: ({ row }) => dateLabel(row.original.last_seen) },
    { id: "referring-answer", header: "Evidence", cell: ({ row }) => row.original.response_id ?
      <Link className="text-link" href={"/dashboard/responses/" + row.original.response_id}>View answer</Link> : "—" },
  ]}/>;
}

const trendOptions = { score: "Visibility score", detection_rate: "Detection rate", share_of_voice: "Share of voice",
  average_position: "Average position", mentions: "Brand mentions", citation_rate: "Citation rate" } as const;

function Trend({ data, citations = false, metric = "score" }: { data: AnalyticsData; citations?: boolean; metric?: keyof typeof trendOptions }) {
  if (!data.trend.length || (!citations && !data.cohort_size)) return <Empty title="No comparable trend yet" description="Comparable observations use the same prompts and collection settings across reporting dates."/>;
  const gradient = citations ? "citation-trend-fill" : "visibility-trend-fill";
  return <div className="chart"><ResponsiveContainer width="100%" height={citations ? 235 : 325}><AreaChart data={data.trend} margin={{ top: 12, right: 14, bottom: 8, left: -15 }}>
    <defs><linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="var(--chart-primary)" stopOpacity={0.25}/><stop offset="100%" stopColor="var(--chart-primary)" stopOpacity={0.01}/></linearGradient></defs>
    <CartesianGrid strokeDasharray="4 4" vertical={false} stroke="var(--line)"/><XAxis dataKey="date" fontSize={11} tickLine={false} axisLine={false} tickFormatter={v => String(v).slice(5)}/>
    <YAxis fontSize={11} tickLine={false} axisLine={false} domain={citations || metric === "mentions" || metric === "average_position" ? [0, "auto"] : [0, 100]}/><Tooltip/>
    <Area type="monotone" name={citations ? "Provider citations" : trendOptions[metric]} dataKey={citations ? "citation_count" : metric} stroke="var(--chart-primary)" strokeWidth={2.5} fill={"url(#" + gradient + ")"} dot={data.trend.length < 4}/>
  </AreaChart></ResponsiveContainer></div>;
}

const competitorColors = ["var(--chart-secondary)", "var(--chart-tertiary)", "var(--chart-quaternary)", "var(--chart-quinary)", "var(--chart-senary)"];

export function CompetitiveCharts({ data, brand }: { data: AnalyticsData; brand: string }) {
  const series = data.competitors.slice(0, 5);
  const names = [brand, ...series.map(item => item.name)];
  const colors = ["var(--chart-primary)", ...competitorColors];
  const history = data.trend.map(item => Object.fromEntries([["date", item.date], ["tracked", item.score],
    ...series.map((competitor, index) => [String(index), competitor.trend?.find(point => point.date === item.date)?.score])]));
  const share = [{ name: brand, value: data.metrics.share_of_voice }, ...data.competitors.map(item => ({ name: item.name, value: item.share_of_voice }))];
  return <div className="dashboard-grid equal">
    <Card title="Matched competitive trends" icon={TrendingUp}>
      {data.cohort_size && series.length ? <ResponsiveContainer width="100%" height={255}><LineChart data={history}>
        <CartesianGrid strokeDasharray="4 4" vertical={false} stroke="var(--line)"/><XAxis dataKey="date" fontSize={11} tickFormatter={value => String(value).slice(5)}/>
        <YAxis domain={[0, 100]} fontSize={11}/><Legend/><Tooltip/>{names.map((name, index) =>
          <Line type="monotone" key={index} name={name} dataKey={index === 0 ? "tracked" : String(index - 1)} stroke={colors[index]} strokeWidth={2}/>)}
      </LineChart></ResponsiveContainer> : <Empty title="No matched competitor observations"/>}
    </Card>
    <Card title="Share of voice" icon={BarChart3}>
      {share.some(item => item.value !== null) ? <ResponsiveContainer width="100%" height={255}><BarChart data={share.slice(0, 10)} layout="vertical" margin={{ left: 10 }}>
        <CartesianGrid strokeDasharray="4 4" horizontal={false} stroke="var(--line)"/><XAxis type="number" domain={[0, 100]} tickFormatter={value => value + "%"} fontSize={11}/>
        <YAxis type="category" dataKey="name" width={90} fontSize={11}/><Tooltip/><Bar name="Share of voice (%)" dataKey="value" fill="var(--chart-primary)" radius={[0, 5, 5, 0]}/>
      </BarChart></ResponsiveContainer> : <Empty title="No brand detections in this cohort"/>}
    </Card>
  </div>;
}

export function Overview({ view, fixed }: { view: string; fixed?: Platform }) {
  const data = useAnalytics(fixed);
  const { project, run } = useWorkspace();
  const [metric, setMetric] = useState<keyof typeof trendOptions>("score");
  const label = fixed ? [platformNames[fixed] + " visibility", "Review collected answers and their supporting evidence."] : viewLabels[view] || viewLabels.overview;
  const isCitations = view === "citations", isSentiment = view === "sentiment";
  const result = data.data;
  return <><div className="analytics-page-title">{project && <span className="analytics-project"><Radar size={15}/>{project.brand}<span>{project.domain}</span></span>}
    <Heading title={label[0]} text={label[1]} action={isSentiment && project?.role && project.role !== "viewer" && result?.metrics.valid_responses ?
    <Button variant="secondary" onClick={() => run({ kind: "enrichment", purpose: "sentiment" })}>Request AI sentiment review</Button> :
    project ? <Button asChild variant="secondary"><Link href="/dashboard/reports">Export report</Link></Button> : undefined}/></div>{!project ? <NoProject/> : <>
    <div className="analytics-filter-panel"><AnalyticsFilters fixed={fixed} drillDown/></div>
    {data.isPending ? <Loading label="Loading collected observations…"/> : <ErrorMessage error={data.error}/>}
    {result && <>
      <div className="data-summary"><Badge tone="purple">{methodNames[result.method]}</Badge><span>{result.provider}</span><span>{result.metrics.valid_responses} valid · {result.metrics.failed_responses} failed</span><span>Scoring {result.scoring_version}</span><span><CalendarDays size={14}/> Updated {dateLabel(result.last_updated)}</span></div>
      {result.truncated && <div className="notice">Showing the most recent 5,000 observations for this view.</div>}
      {!result.metrics.valid_responses && <Card className="analytics-empty"><span className="empty-icon"><Activity size={21}/></span><div>
        <h2>Insufficient data</h2><p>Approve prompts and collect a sample to populate visibility, citation, and sentiment metrics.</p>
      </div><Button asChild variant="secondary"><Link href="/dashboard/prompts">Review prompts</Link></Button></Card>}
      {!isCitations && !isSentiment && <section className="metric-section"><h2>Brand performance</h2><KPI data={result}/></section>}
      {view === "platforms" && !fixed && <div className="project-grid">{Object.entries(platformNames).map(([slug, name]) => <Card title={name} key={slug} icon={Globe2}><p>{slug === "claude" ? "Model replies" : "Model replies and consumer-interface observations"}</p><Button asChild variant="secondary" size="small"><Link href={"/dashboard/platforms/" + slug}>View {name}</Link></Button></Card>)}</div>}
      {isCitations ? <><Card title="Citation history" icon={TrendingUp}><Trend data={result} citations/></Card><Card title="Cited domains" icon={Globe2}><Sources rows={result.domains}/></Card><Card title="Cited pages" icon={Link2}><Sources rows={result.cited_pages} pages/></Card></> :
        isSentiment ? <>
          <Card title="Brand sentiment" icon={MessageCircle}><p className="subtle">Automated assessment of language around tracked entities.</p>
            {Object.values(result.metrics.sentiment).some(Boolean) ? <ResponsiveContainer width="100%" height={250}><BarChart data={Object.entries(result.metrics.sentiment).map(([name, count]) => ({ name, count }))}><CartesianGrid vertical={false} stroke="var(--line)"/><XAxis dataKey="name" fontSize={12}/><YAxis allowDecimals={false}/><Tooltip/><Bar dataKey="count" fill="var(--chart-primary)" radius={[5, 5, 0, 0]}/></BarChart></ResponsiveContainer> : <Empty title="No sentiment evidence"/>}</Card>
          <Card title="Competitor sentiment"><DataTable rows={result.competitors} columns={[{ accessorKey: "name", header: "Competitor" }, ...["positive", "neutral", "negative", "mixed", "insufficient context"].map(name => ({ id: name, header: human(name), cell: ({ row }: { row: { original: MetricRow } }) => row.original.sentiment[name] || 0 }))]}/></Card>
          <Card title="Sentiment by date"><DataTable rows={result.trend} columns={[{ accessorKey: "date", header: "Date" }, ...["positive", "neutral", "negative", "mixed"].map(name => ({ id: name, header: human(name), cell: ({ row }: { row: { original: AnalyticsData["trend"][number] } }) => row.original.sentiment[name] || 0 }))]}/></Card>
        </> : <>
          <div className="performance-grid"><Card title="Brand performance over time" icon={Activity}
            action={<label className="trend-select"><span className="sr-only">Chart metric</span><select className="select select-sm" value={metric} onChange={event => setMetric(event.target.value as keyof typeof trendOptions)}>
              {Object.entries(trendOptions).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>}>
            <p className="subtle">{result.cohort_size} matched prompt and collection cohorts</p><Trend data={result} metric={metric}/></Card>
            <Card title="Competitor leaderboard" icon={Target}><div className="ranking-row tracked"><span>{project.brand}</span><strong>{fmt(result.metrics.score)}</strong></div>
              {[...result.competitors].filter(row => row.score != null).sort((a, b) => (b.score || 0) - (a.score || 0)).slice(0, 5).map((row, index) =>
                <Link href="/dashboard/competitors" className="ranking-row" key={row.id}><span><i aria-hidden="true" style={{ color: competitorColors[index] }}>●</i>{row.name}</span><strong>{fmt(row.score)}</strong></Link>)}
              {!result.competitors.some(row => row.valid_responses > 0) && <Empty title="No comparative observations"/>}
            </Card></div>
          <div className="dashboard-grid"><Card title="Citation activity" icon={Link2}><Trend data={result} citations/></Card>
            <Card title="Visibility by platform" icon={BarChart3}>{result.platforms.length ? <div className="platform-list">{result.platforms.map(row => <div key={row.name}><Link className="text-link" href={"/dashboard/platforms/" + row.name}>{platformNames[row.name]}</Link><div><i style={{ width: (row.score || 0) + "%" }}/></div><strong>{fmt(row.score)}</strong></div>)}</div> : <Empty title="No platform observations"/>}</Card></div>
          <Card title="Competitive comparison" icon={Target}><MetricTable rows={result.competitors} title="Competitor" empty="No approved competitors"/></Card>
          {!!result.metrics.valid_responses && <CompetitiveCharts data={result} brand={project.brand}/>}
          <Card title="Prompt performance" icon={MessageCircle}><MetricTable rows={[...result.prompts].sort((a, b) => (b.score ?? -1) - (a.score ?? -1))} title="Prompt" empty="No measured prompts"/></Card>
          <Card title="Topic visibility" icon={Layers}><MetricTable rows={result.topics} title="Topic"/></Card>
          <Card title="Recent AI responses" icon={MessageCircle} action={<Button asChild variant="ghost" size="small"><Link href="/dashboard/responses">Explore answers</Link></Button>}><DataTable rows={result.recent} columns={[
            { accessorKey: "prompt_text", header: "Prompt", cell: ({ row }) => <Link className="text-link" href={"/dashboard/responses/" + row.original.id}>{row.original.prompt_text}</Link> },
            { accessorKey: "platform", header: "Platform", cell: ({ row }) => platformNames[row.original.platform] },
            { accessorKey: "model", header: "Model" }, { accessorKey: "status", header: "Status" }, { accessorKey: "created_at", header: "Observed", cell: ({ row }) => dateLabel(row.original.created_at) },
          ]}/></Card>
          <Card title="Top cited sources" icon={Link2}><Sources rows={result.domains.slice(0, 5)}/></Card>
        </>}
    </>}
  </>}</>;
}

function DetectionEditor({ answer, entity, onClose }: { answer: Answer; entity: Answer["entities"][string]; onClose: () => void }) {
  const { project } = useWorkspace();
  const correction = useAction((form: FormData) => api("/ai-responses/" + project!.id + "/" + answer.id + "/entities/" + entity.id, "PATCH", {
    position: form.get("position") ? Number(form.get("position")) : null, recommended: form.has("recommended"), sentiment: form.get("sentiment"),
  }), "Detection updated.", onClose);
  return <Dialog title={"Review " + entity.name} onClose={onClose}><form className="form" onSubmit={event => { event.preventDefault(); correction.mutate(new FormData(event.currentTarget)); }}>
    <p>{entity.evidence}</p><Field label="Recommendation position"><input name="position" type="number" min={1} max={100} defaultValue={entity.position ?? ""}/></Field>
    <label className="check-label"><input className="checkbox checkbox-primary checkbox-sm" name="recommended" type="checkbox" defaultChecked={entity.recommended}/> Recommended</label>
    <Field label="Sentiment"><select name="sentiment" defaultValue={entity.sentiment}>{["positive", "negative", "neutral", "mixed", "insufficient context"].map(value => <option key={value}>{value}</option>)}</select></Field>
    <ErrorMessage error={correction.error}/><Button disabled={correction.isPending}>Save correction</Button></form></Dialog>;
}

function highlight(text: string, names: string[]) {
  const matchers = names.filter(Boolean).sort((a, b) => b.length - a.length).map(name => name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (!matchers.length) return text;
  return text.split(new RegExp("(" + matchers.join("|") + ")", "gi")).map((part, index) => index % 2 ? <mark key={index}>{part}</mark> : part);
}

export function Responses({ responseId }: { responseId?: string }) {
  const { project, filters } = useWorkspace();
  const [search, setSearch] = useState("");
  const [model, setModel] = useState("");
  const [sentiment, setSentiment] = useState("");
  const [brand, setBrand] = useState("");
  const [competitor, setCompetitor] = useState("");
  const [cited, setCited] = useState("");
  const [offset, setOffset] = useState(0);
  const [entity, setEntity] = useState<Answer["entities"][string]>();
  const query = queryString({ ...filters, search, model, sentiment, brand_detected: brand, competitor_detected: competitor, cited, offset });
  const data = useData<{ items: Answer[]; next_offset: number | null }>(project && !responseId ? "/ai-responses/" + project.id + query : null);
  const detail = useData<Answer>(project && responseId ? "/ai-responses/" + project.id + "/" + responseId : null);
  const answer = detail.data;
  if (!project) return <NoProject/>;
  if (responseId) return <><Heading title="AI response" text="Inspect the original answer and the evidence extracted from it." action={<Button asChild variant="secondary"><Link href="/dashboard/responses">Back to responses</Link></Button>}/>
    <ErrorMessage error={detail.error}/>{detail.isPending && <Loading/>}{answer && <>
      <div className="data-summary"><Badge tone="purple">{platformNames[answer.platform]}</Badge><span>{methodNames[answer.method]}</span><span>{answer.provider}</span><span>{answer.model || "Model unavailable"}</span><span>{dateLabel(answer.created_at)}</span></div>
      <Card title="Prompt"><p>{answer.prompt_text}</p></Card>
      <Card title="Original answer" icon={MessageCircle}>{answer.error && <ErrorMessage error={answer.error}/>}<div className="answer-text">{highlight(answer.answer, Object.values(answer.entities).map(item => item.name))}</div></Card>
      <Card title="Detected entities" icon={Target}><DataTable rows={Object.values(answer.entities)} columns={[
        { accessorKey: "name", header: "Entity" }, { accessorKey: "kind", header: "Type" }, { accessorKey: "position", header: "Rank", cell: ({ row }) => row.original.position ?? "—" },
        { accessorKey: "sentiment", header: "Sentiment" }, { accessorKey: "evidence", header: "Excerpt" }, { id: "edit", header: "", cell: ({ row }) => project.role === "admin" ? <Button variant="ghost" size="small" onClick={() => setEntity(row.original)}>Review</Button> : null },
      ]}/></Card>
      <Card title="Citations" icon={Link2}><DataTable rows={answer.citations} empty="No citation evidence provided" columns={[
        { accessorKey: "url", header: "Source", cell: ({ row }) => <a className="text-link source-link" href={row.original.url} rel="noreferrer" target="_blank">{row.original.title || row.original.url}</a> },
        { accessorKey: "kind", header: "Provenance", cell: ({ row }) => row.original.kind === "provider" ? "Provider citation" : "Text URL" },
      ]}/></Card>
      <Card title="Collection details"><dl className="details-grid"><dt>Task ID</dt><dd>{answer.collection?.task_id || "—"}</dd><dt>Target country</dt><dd>{answer.country || "Not targeted"}</dd><dt>Prompt language</dt><dd>{answer.language || "—"}</dd><dt>Web search</dt><dd>{answer.web_search == null ? "Unavailable" : answer.web_search ? "Enabled" : "Disabled"}</dd><dt>Tokens</dt><dd>{answer.collection?.input_tokens ?? "—"} input / {answer.collection?.output_tokens ?? "—"} output</dd><dt>Citation availability</dt><dd>{answer.citation_status}</dd></dl></Card>
    </>}{answer && entity && <DetectionEditor answer={answer} entity={entity} onClose={() => setEntity(undefined)}/>}</>;
  return <><Heading title="AI responses" text="Find and inspect the answers behind your metrics."/><AnalyticsFilters/>
    <Card><div className="filters response-filters"><Field label="Search questions or answers"><input placeholder="Search responses" value={search} onChange={e => { setSearch(e.target.value); setOffset(0); }}/></Field>
      <Field label="Model"><input placeholder="Any model" value={model} onChange={e => { setModel(e.target.value); setOffset(0); }}/></Field>
      <Field label="Sentiment"><select value={sentiment} onChange={e => { setSentiment(e.target.value); setOffset(0); }}><option value="">Any sentiment</option>{["positive", "negative", "neutral", "mixed", "insufficient context"].map(value => <option key={value}>{value}</option>)}</select></Field>
      {([["Brand detection", brand, setBrand], ["Competitor detection", competitor, setCompetitor], ["Provider citation", cited, setCited]] as const).map(([label, value, setter]) => <Field label={label} key={label}><select value={value} onChange={e => { setter(e.target.value); setOffset(0); }}><option value="">Any</option><option value="true">Present</option><option value="false">Absent</option></select></Field>)}
    </div><ErrorMessage error={data.error}/>{data.isPending ? <Loading/> : <DataTable rows={data.data?.items || []} empty="No collected answers for these filters" columns={[
      { accessorKey: "prompt_text", header: "Prompt", cell: ({ row }) => <Link className="text-link" href={"/dashboard/responses/" + row.original.id}>{row.original.prompt_text}</Link> },
      { accessorKey: "platform", header: "Platform", cell: ({ row }) => platformNames[row.original.platform] },
      { accessorKey: "method", header: "Collection", cell: ({ row }) => methodNames[row.original.method] },
      { accessorKey: "status", header: "Status", cell: ({ row }) => <Badge tone={row.original.status === "complete" ? "green" : "amber"}>{row.original.status}</Badge> },
      { accessorKey: "created_at", header: "Observed", cell: ({ row }) => dateLabel(row.original.created_at) },
    ]}/>}<div className="button-row pagination">{offset > 0 && <Button variant="secondary" size="small" onClick={() => setOffset(Math.max(0, offset - 25))}>Previous</Button>}{data.data?.next_offset != null && <Button variant="secondary" size="small" onClick={() => setOffset(data.data!.next_offset!)}>Next</Button>}</div></Card>
  </>;
}
