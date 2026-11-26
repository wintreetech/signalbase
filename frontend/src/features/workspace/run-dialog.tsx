"use client";

import { useState } from "react";
import { Play } from "lucide-react";
import Link from "next/link";
import { Badge, Dialog, ErrorMessage, Field } from "@/components/common";
import { Button } from "@/components/ui/button";
import { methodNames, platformNames, dollars, human } from "@/lib/utils";
import { api } from "@/services/api";
import type { Estimate, Job, Method, Platform, Project } from "@/types";
import { type RunOption, useAction } from "./context";

export function RunDialog({ project, option, initialMethod, onClose }: { project: Project; option: RunOption; initialMethod: Method; onClose: () => void }) {
  const kind = option.kind || "analysis";
  const [method, setMethod] = useState(initialMethod);
  const [platforms, setPlatforms] = useState<Platform[]>(project.platforms.filter(x => initialMethod !== "consumer_interface" || x !== "claude"));
  const [quote, setQuote] = useState<Estimate>();
  const [job, setJob] = useState<Job>();
  const [agreed, setAgreed] = useState(false);
  const [fresh, setFresh] = useState(false);
  const [webSearch, setWebSearch] = useState(false);
  const quoteAction = useAction(() => api<Estimate>("/projects/" + project.id + "/estimates", "POST", {
    kind, method, platforms, force_refresh: fresh, web_search: webSearch, ...(option.promptId ? { prompt_ids: [option.promptId] } : {}),
    ...(option.purpose ? { purpose: option.purpose } : {}),
  }), undefined, value => { setQuote(value); setAgreed(false); });
  const approval = useAction(() => api<Job>("/projects/" + project.id + "/runs", "POST", { estimate_id: quote!.id, authorized: true }),
    "Analysis queued.", setJob);
  const switchMethod = (next: Method) => {
    setMethod(next);
    setPlatforms(project.platforms.filter(x => next !== "consumer_interface" || x !== "claude"));
    setQuote(undefined);
  };
  return <Dialog title={kind === "analysis" ? "Run analysis" : "Run " + human(kind)} onClose={onClose}>
    {job ? <div className="form"><div className="notice">Run status <Badge tone="purple">{job.status}</Badge></div>
      <p>You can follow progress and outcomes in Monitoring.</p><Button asChild onClick={onClose}><Link href="/dashboard/monitoring">View monitoring</Link></Button></div> :
      <form className="form" onSubmit={event => { event.preventDefault(); quoteAction.mutate(); }}>
        {kind === "analysis" ? <>
          <Field label="Collection method"><select value={method} onChange={e => switchMethod(e.target.value as Method)}><option value="model_api">Model API</option><option value="consumer_interface">Consumer interface</option></select></Field>
          <fieldset><legend>Platforms</legend><div className="checkbox-row">{project.platforms.filter(x => method !== "consumer_interface" || x !== "claude").map(platform =>
          <label className="check-label" key={platform}><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" checked={platforms.includes(platform)} onChange={event => {
            setPlatforms(event.target.checked ? [...platforms, platform] : platforms.filter(item => item !== platform)); setQuote(undefined);
          }}/>{platformNames[platform]}</label>)}</div></fieldset>
          {method === "model_api" && <label className="check-label"><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" checked={webSearch} onChange={e => { setWebSearch(e.target.checked); setQuote(undefined); }}/> Request web search where the selected model supports it</label>}
          <label className="check-label"><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" checked={fresh} onChange={e => { setFresh(e.target.checked); setQuote(undefined); }}/> Collect a fresh sample</label>
          <p className="subtle">{option.promptId ? "This run uses the selected approved prompt." : "This run uses all active, approved prompts."} {methodNames[method]} results have their own reporting view.</p>
        </> : <p className="subtle">{kind === "enrichment" ? "Send approved project context to OpenAI for this task." : "Retrieve a separate DataForSEO research dataset."}</p>}
        <ErrorMessage error={quoteAction.error || approval.error}/>
        {!quote && <Button disabled={quoteAction.isPending || (kind === "analysis" && !platforms.length)}>{quoteAction.isPending ? "Estimating…" : "Estimate cost"}</Button>}
        {quote && <div className="quote"><div><span>{quote.credits_enforced ? "Credits required" : "Estimated maximum"}</span><strong>{quote.credits_enforced ? quote.credits_required.toLocaleString() : dollars(quote.ceiling_usd)}</strong></div><p>{quote.executions} new requests · {quote.cached} cached</p>
          <ErrorMessage error={quote.reason}/>
          <label className="check-label"><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" checked={agreed} disabled={!quote.ready} onChange={event => setAgreed(event.target.checked)}/>I authorize this run at the displayed estimate.</label>
          <Button type="button" disabled={!quote.ready || !agreed || approval.isPending} onClick={() => approval.mutate()}><Play size={15}/> Confirm and run</Button>
        </div>}
      </form>}
  </Dialog>;
}
