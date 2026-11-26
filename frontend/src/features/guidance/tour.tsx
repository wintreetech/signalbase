"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Check, CircleHelp, Compass, PanelBottomClose, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { fundingAmount } from "@/features/commerce/amount";
import { ProductPreview } from "@/features/marketing/preview";
import { api } from "@/services/api";
import type { User } from "@/types";
import { adminSteps, publicSteps, workspaceSteps } from "./steps";

export function WorkspaceTour({ operator = false, compact = false, account }: { operator?: boolean; compact?: boolean; account?: User }) {
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState(0);
  const [minimized, minimize] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLElement>(null);
  const autoOpened = useRef(false);
  const router = useRouter();
  const query = useQueryClient();
  const steps = operator ? adminSteps : workspaceSteps;
  const storageKey = operator ? "signalbase.operator-tour" : "signalbase.workspace-tour:" + account?.id;
  const pendingWelcome = account?.welcome_tour_pending;
  function savedStep() {
    const index = Number(window.localStorage.getItem(storageKey));
    return Number.isInteger(index) && index >= 0 && index < steps.length ? index : 0;
  }
  function visit(index: number) {
    setStep(index);
    window.localStorage.setItem(storageKey, String(index));
    minimize(false);
    const path = steps[index].path;
    const current = new URL(window.location.href);
    const amount = fundingAmount(current.pathname === "/dashboard/credits" ? current.searchParams.get("amount") :
      current.pathname === "/dashboard/onboarding" ? current.searchParams.get("fund") : null);
    router.push(amount && path === "/dashboard/onboarding" ? path + "?fund=" + amount :
      amount && path === "/dashboard/credits" ? path + "?amount=" + amount : path);
  }
  function start() {
    setOpen(true);
    visit(savedStep());
  }
  function close(finished = false) {
    if (finished) window.localStorage.removeItem(storageKey);
    if (pendingWelcome && account) {
      const id = account.id;
      window.localStorage.setItem(storageKey + ":dismissed", "1");
      api("/auth/welcome-tour/dismiss", "POST").then(() => {
        query.setQueryData<User>(["session"], user => user?.id === id ? { ...user, welcome_tour_pending: false } : user);
      }).catch(() => {});
    }
    setOpen(false);
    trigger.current?.focus();
  }
  useEffect(() => {
    if (!pendingWelcome || autoOpened.current || window.localStorage.getItem(storageKey + ":dismissed")) return;
    autoOpened.current = true;
    const index = Number(window.localStorage.getItem(storageKey));
    setStep(Number.isInteger(index) && index >= 0 && index < steps.length ? index : 0);
    setOpen(true);
  }, [pendingWelcome, storageKey, steps.length]);
  useEffect(() => {
    if (!open) return;
    panel.current?.focus({ preventScroll: true });
    function dismiss(event: KeyboardEvent) {
      if (event.key === "Escape" && !document.querySelector("dialog[open]")) {
        trigger.current?.click();
      }
    }
    window.addEventListener("keydown", dismiss);
    return () => window.removeEventListener("keydown", dismiss);
  }, [open]);
  const current = steps[step];
  const label = operator ? "Admin walkthrough" : "Product walkthrough";
  return <><Button ref={trigger} className={compact ? "tour-launch compact-tour" : "tour-launch"} variant="secondary" size={compact ? "icon" : "small"}
    aria-expanded={open} aria-controls={open ? (operator ? "operator-tour-panel" : "workspace-tour-panel") : undefined} aria-label={label}
    onClick={() => open ? close() : start()}><CircleHelp size={17}/>{!compact && <span>{label}</span>}</Button>
    {open && <section id={operator ? "operator-tour-panel" : "workspace-tour-panel"} className={minimized ? "guided-tour minimized" : "guided-tour"}
      ref={panel} tabIndex={-1} aria-label={label}>
      <header><span><Compass size={17}/>{label}</span><div className="button-row">
        <Button variant="ghost" size="icon" aria-label={minimized ? "Expand tour" : "Minimize tour"} onClick={() => minimize(!minimized)}><PanelBottomClose size={16}/></Button>
        <Button variant="ghost" size="icon" aria-label="Close tour" onClick={() => close()}><X size={17}/></Button></div></header>
      {!minimized && <div className="guided-tour-body"><div className="tour-progress"><span>Step {step + 1} of {steps.length}</span><progress className="progress progress-primary" value={step + 1} max={steps.length} aria-label="Walkthrough progress"/></div>
        {!operator && step === 0 && pendingWelcome && <p className="tour-welcome">Welcome to Signalbase. Follow the tour from your first brand setup through collecting answers and sharing results. You can minimize it while you work.</p>}
        <div aria-live="polite"><h2>{current.title}</h2><p>{current.summary}</p></div>
        <ul>{current.tasks.map(task => <li key={task}><Check size={15}/><span>{task}</span></li>)}</ul>
        <Button type="button" className="tour-open-screen" variant="ghost" size="small" onClick={() => { visit(step); if (!operator) minimize(true); }}>Open {current.label.toLowerCase()}</Button>
        <div className="button-row tour-actions"><Button variant="secondary" size="small" disabled={step === 0} onClick={() => visit(step - 1)}>Back</Button>
          <Button size="small" onClick={() => step === steps.length - 1 ? close(true) : visit(step + 1)}>{step === steps.length - 1 ? "Finish tour" : "Next step"}</Button></div>
        <label className="tour-jump"><span className="sr-only">Jump to a walkthrough step</span><select className="select" value={step} onChange={event => visit(Number(event.target.value))}>
          {steps.map((entry, index) => <option key={entry.label} value={index}>{entry.label}</option>)}</select></label>
      </div>}
    </section>}
  </>;
}

export function PublicTour() {
  const [index, show] = useState(0);
  const current = publicSteps[index];
  return <main className="site-width public-tour-page">
    <div className="detail-hero"><span className="eyebrow"><Compass size={16}/> Product tour</span><h1>See how Signalbase works.</h1>
      <p>Walk through setup, AI collection, and the reports you can share. The preview uses illustrative data.</p></div>
    <div className="public-tour-layout">
      <nav aria-label="Product tour steps">{publicSteps.map((entry, step) => <button type="button" key={entry.label}
        aria-current={step === index ? "step" : undefined} onClick={() => show(step)}>{entry.label}</button>)}</nav>
      <section className="tour-story" aria-label="Current tour step">
        <div className="tour-progress"><span>Step {index + 1} of {publicSteps.length}</span><progress className="progress progress-primary" max={publicSteps.length} value={index + 1} aria-label="Tour progress"/></div>
        <div aria-live="polite"><h2>{current.title}</h2><p>{current.summary}</p></div>
        <ul>{current.tasks.map(task => <li key={task}><Check size={17}/>{task}</li>)}</ul>
        <div className="button-row tour-actions"><Button type="button" variant="secondary" disabled={!index} onClick={() => show(index - 1)}>Previous</Button>
          {index < publicSteps.length - 1 ? <Button type="button" onClick={() => show(index + 1)}>Next</Button> : <Button asChild><Link href="/register">Create your workspace</Link></Button>}</div>
        {index >= 5 && index <= 9 && <ProductPreview/>}
      </section>
    </div>
    <div className="enterprise-band"><div><h2>Ready to try your own data?</h2><p>Guided setup helps you create a project and prepare your first prompts.</p></div><Button asChild><Link href="/register?next=%2Fdashboard%2Fonboarding">Start guided setup</Link></Button></div>
  </main>;
}
