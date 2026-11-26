"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Building2, Check, Compass, Globe2, Radar, Sparkles } from "lucide-react";
import { Card, ErrorMessage, Field, Heading, Loading } from "@/components/common";
import { Button } from "@/components/ui/button";
import { useData } from "@/hooks/use-data";
import { platformNames } from "@/lib/utils";
import { api } from "@/services/api";
import { useAction, useWorkspace } from "@/features/workspace/context";
import type { Platform } from "@/types";

const steps = ["Business", "Audience", "Competitors", "Platforms", "Prompts", "Monitoring", "Review"];
type Draft = { step: number; workspace: string; website: string; brand: string; industry: string; audience: string; country: string; language: string; competitors: string[]; platforms: Platform[]; prompt: string; cadence: string; project_id: string | null };
const blank: Draft = { step: 0, workspace: "", website: "", brand: "", industry: "", audience: "", country: "India", language: "en",
  competitors: [], platforms: ["chatgpt", "claude", "gemini"], prompt: "", cadence: "manual", project_id: null };

export function Onboarding({ fundingAmount }: { fundingAmount?: number }) {
  const { selectProject } = useWorkspace();
  const router = useRouter();
  const stored = useData<Draft>("/account/onboarding");
  const next = fundingAmount ? "/dashboard/credits?amount=" + fundingAmount : "/dashboard/prompts";
  const [draft, setDraft] = useState<Draft | null>(null);
  const [competitors, setCompetitors] = useState("");
  useEffect(() => {
    if (stored.data && draft === null) { setDraft(stored.data); setCompetitors(stored.data.competitors.join(", ")); }
  }, [stored.data, draft]);
  const save = useAction((value: Draft) => api<Draft>("/account/onboarding", "PUT", value), undefined, setDraft);
  const complete = useAction((value: Draft) => api<{ project_id: string }>("/account/onboarding/complete", "POST", value), "Workspace created.", value => {
    selectProject(value.project_id); router.push(next);
  });
  function update(values: Partial<Draft>) { setDraft(current => ({ ...(current || blank), ...values })); }
  function move(step: number) { save.mutate({ ...(draft || blank), step, competitors: competitors.split(",").map(item => item.trim()).filter(Boolean).slice(0, 12) }); }
  const current = draft || blank;
  return <><Heading title="Set up your workspace" text="Define who you want to track, which questions matter, and where to measure visibility."/>
    <ErrorMessage error={stored.error || save.error || complete.error}/>
    {stored.isPending || (!draft && !stored.error) ? <Loading label="Loading setup progress…"/> :
      current.project_id ? <Card title="Workspace ready" icon={Check}><p>Review your saved prompts and choose what to track.</p>
        <Button asChild onClick={() => selectProject(current.project_id!)}><Link href={next}>{fundingAmount ? "Continue to wallet" : "Review prompts"}</Link></Button></Card> :
      <div className="onboard-layout"><nav aria-label="Setup steps"><ol>{steps.map((title, index) => <li key={title} aria-current={index === current.step ? "step" : undefined}>
        <span>{index < current.step ? <Check size={15}/> : index + 1}</span>{title}</li>)}</ol></nav>
      <Card className="onboard-card" title={steps[current.step]} icon={current.step === 0 ? Building2 : current.step === 3 ? Radar : Compass}>
        <form className="form" onSubmit={event => { event.preventDefault(); current.step < 6 ? move(current.step + 1) : complete.mutate({ ...current, competitors: competitors.split(",").map(item => item.trim()).filter(Boolean).slice(0, 12) }); }}>
          {current.step === 0 && <><Field label="Workspace name"><input required maxLength={120} value={current.workspace} onChange={e => update({ workspace: e.target.value })}/></Field>
          <Field label="Website URL"><input required placeholder="example.com" value={current.website} onChange={e => update({ website: e.target.value })}/></Field>
          <div className="form-grid"><Field label="Brand name"><input required maxLength={120} value={current.brand} onChange={e => update({ brand: e.target.value })}/></Field>
          <Field label="Industry"><input maxLength={120} placeholder="e.g. Accounting software" value={current.industry} onChange={e => update({ industry: e.target.value })}/></Field></div></>}
          {current.step === 1 && <><Field label="Customer category"><input placeholder="e.g. Small business owners" value={current.audience} onChange={e => update({ audience: e.target.value })}/></Field>
          <div className="form-grid"><Field label="Target country"><input required value={current.country} onChange={e => update({ country: e.target.value })}/></Field>
          <Field label="Language code"><input required pattern="[a-z]{2,3}(-[A-Za-z0-9]{2,8})?" value={current.language} onChange={e => update({ language: e.target.value })}/></Field></div></>}
          {current.step === 2 && <Field label="Competitor brands" help="Separate names with commas. You can add domains and aliases after setup."><textarea rows={4} value={competitors} onChange={e => setCompetitors(e.target.value)}/></Field>}
          {current.step === 3 && <fieldset><legend>AI platforms to track</legend><div className="checkbox-row">{Object.entries(platformNames).map(([key, label]) =>
            <label key={key} className="check-label"><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" checked={current.platforms.includes(key as Platform)} onChange={e => update({
              platforms: e.target.checked ? [...current.platforms, key as Platform] : current.platforms.filter(item => item !== key),
            })}/>{label}</label>)}</div></fieldset>}
          {current.step === 4 && <><p>We’ll create starter prompt drafts from your industry. You can review, group, and approve them after setup.</p>
            <Field label="Add a custom prompt (optional)"><textarea rows={4} maxLength={500} value={current.prompt} onChange={e => update({ prompt: e.target.value })}/></Field></>}
          {current.step === 5 && <><Field label="Preferred cadence"><select value={current.cadence} onChange={e => update({ cadence: e.target.value })}>
            <option value="manual">Manual analyses</option><option value="weekly">Weekly</option><option value="daily">Daily</option><option value="custom">Custom</option></select></Field>
              <p>When available, recurring runs require wallet credits and separate approval in Monitoring.</p></>}
          {current.step === 6 && <div className="onboard-review"><span className="feature-icon teal"><Sparkles size={20}/></span>
            <h3>{current.brand || "Your brand"}</h3><p><Globe2 size={15}/> {current.website} · {current.country} · {current.language}</p>
            <p>{current.platforms.map(platform => platformNames[platform]).join(", ")} · {current.cadence} cadence</p>
            <p>Creating the workspace uses zero credits. You’ll be able to estimate exact credits once you approve the prompts and select a collection method.</p></div>}
          <div className="button-row">{current.step > 0 && <Button variant="secondary" type="button" onClick={() => move(current.step - 1)} disabled={save.isPending}>Back</Button>}
            <Button disabled={save.isPending || complete.isPending || (current.step === 3 && current.platforms.length === 0)}>{current.step === 6 ? "Create workspace and review prompts" : "Save and continue"}</Button></div>
        </form>
      </Card></div>}
  </>;
}
