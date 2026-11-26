"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Calculator, Coins, SlidersHorizontal, Wallet } from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { Card, Empty, ErrorMessage, Field, Loading } from "@/components/common";
import { Button } from "@/components/ui/button";
import { useData } from "@/hooks/use-data";
import { platformNames } from "@/lib/utils";
import { api } from "@/services/api";
import { CurrencyPicker, formatMoney, usePreferences } from "./preferences";
import type { Pricing, Rate, TopUpOffer } from "./types";

const methods = [["model_api", "Model API"], ["consumer_interface", "Consumer interface"]];
const presets = [10, 25, 50, 100, 250, 500, 1000];

type TopUpSelectorProps = {
  offer: TopUpOffer;
  initialAmount?: number;
  onReview?: (amount: number, credits: number) => void;
  disabled?: boolean;
  preview?: { currency: string; exchange: Rate };
};

export function TopUpSelector({ offer, initialAmount = 25, onReview, disabled, preview }: TopUpSelectorProps) {
  const router = useRouter();
  const { min_usd: minimum, max_usd: maximum, credits_per_usd: rate } = offer;
  const [value, setValue] = useState(String(Math.min(maximum, Math.max(minimum, initialAmount))));
  const amount = Number(value);
  const valid = Number.isInteger(amount) && amount >= minimum && amount <= maximum;
  const credits = valid ? amount * rate : 0;
  const walletPath = "/dashboard/credits?amount=" + amount;
  const choose = (amount: number) => setValue(String(amount));
  return <form className="wallet-quote" onSubmit={event => {
    event.preventDefault();
    if (!valid || disabled) return;
    if (onReview) onReview(amount, credits);
    else router.push(walletPath);
  }}>
    <div className="wallet-amount">
      <div><h2>Choose a top-up amount</h2><p>Add credits whenever you need them, from {formatMoney(minimum * 100)} to {formatMoney(maximum * 100)} USD.</p></div>
      <Field label="Amount in USD"><input className="input" inputMode="numeric" type="number" min={minimum} max={maximum} step={1} value={value} required onChange={event => setValue(event.target.value)}/></Field>
      <div><input className="range range-primary" type="range" aria-label="Top-up amount in USD" aria-valuetext={formatMoney((valid ? amount : minimum) * 100) + " USD"}
        min={minimum} max={maximum} step={1} value={valid ? amount : minimum} onChange={event => choose(Number(event.target.value))}/>
        <div className="wallet-range-labels" aria-hidden="true"><span>{formatMoney(minimum * 100)}</span><span>{formatMoney(maximum * 100)}</span></div></div>
      <div className="wallet-presets" role="group" aria-label="Quick amounts">{presets.filter(preset => preset >= minimum && preset <= maximum).map(preset =>
        <button className="btn btn-outline btn-sm" type="button" key={preset} aria-pressed={valid && amount === preset} onClick={() => choose(preset)}>{formatMoney(preset * 100)}</button>)}</div>
    </div>
    <div className="wallet-quote-total">
      <Wallet size={22} aria-hidden="true"/>
      <div aria-live="polite"><span>Credits added to your wallet</span><strong>{valid ? credits.toLocaleString() : "—"}</strong></div>
      <div className="wallet-quote-price"><span>One-time payment</span><b>{valid ? formatMoney(amount * 100) + " USD" : "—"}</b></div>
      {preview && valid && <p className="wallet-equivalent">Approx. {formatMoney(Math.round(amount * Number(preview.exchange.rate) * (preview.currency === "JPY" ? 1 : 100)), preview.currency)} · invoice in USD</p>}
      <p>{rate.toLocaleString()} credits per US dollar. Purchased credits stay in your wallet until used.</p>
      {onReview ? <Button disabled={!valid || disabled}>Review top-up</Button> : valid ? <Button asChild><Link href={walletPath}>Add credits to my wallet</Link></Button> : <Button type="button" disabled>Add credits to my wallet</Button>}
    </div>
  </form>;
}

export function PricingPage() {
  const { currency } = usePreferences();
  const data = useData<Pricing>("/pricing?currency=" + currency);
  const info = data.data;
  return <main className="commercial-page wallet-pricing">
    <div className="site-width commercial-intro"><span className="eyebrow"><Coins size={16}/> Pay-as-you-go pricing</span>
      <h1>Buy credits as you need them.</h1>
      <p>Fund your workspace wallet once and use its balance for AI visibility runs, keyword research, and AI-assisted insights.</p>
    </div>
    <div className="site-width commercial-content">
      <ErrorMessage error={data.error}/>
      {data.isPending ? <Loading label="Loading wallet pricing…"/> : info && <TopUpSelector offer={info.top_up}
        preview={currency !== "USD" && info.exchange && !info.exchange.stale ? { currency, exchange: info.exchange } : undefined}/>}
      <div className="wallet-pricing-settings"><CurrencyPicker/><span>Display estimates in your currency. Wallet invoices are issued in USD.</span></div>
      <CreditCalculator/>
      <section className="pricing-questions"><h2>Pricing questions</h2>
        <details><summary>When are credits used?</summary><p>The app shows the credit cost before you approve fresh AI collection or AI-assisted research. Viewing stored analytics, running a standard website audit, and downloading existing reports use zero credits.</p></details>
        <details><summary>When are credits added?</summary><p>Choose an amount and request a wallet invoice. Your credit balance updates after payment is confirmed.</p></details>
        <details><summary>Can I top up again?</summary><p>Yes. Buy credits as often as needed. Each top-up is a one-time payment and purchased credits have no expiry.</p></details>
      </section>
    </div>
  </main>;
}

type Estimate = { answers: number; credits: number; runs: number; estimated_usd: number; breakdown: { platform: string; answers: number; credits_per_answer: number; credits: number }[] };

function CreditCalculator() {
  const [method, setMethod] = useState("model_api");
  const estimate = useMutation({ mutationFn: (form: FormData) => api<Estimate>("/pricing/calculator", "POST", {
    brands: Number(form.get("brands")), prompts: Number(form.get("prompts")), samples: Number(form.get("samples")),
    platforms: form.getAll("platforms"), method, runs: Number(form.get("runs")),
  }) });
  return <section className="credit-calculator" id="credit-calculator">
    <div className="calculator-intro"><span className="eyebrow"><Calculator size={16}/> Credit calculator</span><h2>Estimate your credit usage.</h2><p>Choose the number of analysis runs you want to fund.</p></div>
    <div className="calculator-grid"><form className="form" onSubmit={event => { event.preventDefault(); estimate.mutate(new FormData(event.currentTarget)); }}>
      <div className="form-grid"><Field label="Brands"><input name="brands" type="number" min={1} max={250} defaultValue={1} required/></Field>
      <Field label="Prompts per brand"><input name="prompts" type="number" min={1} max={1000} defaultValue={10} required/></Field>
      <Field label="Analysis runs"><input name="runs" type="number" min={1} max={60} defaultValue={5} required/></Field>
      <Field label="Collection method"><select value={method} onChange={e => { setMethod(e.target.value); estimate.reset(); }}>{methods.map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></Field>
      <Field label="Samples per run"><input name="samples" type="number" min={1} max={10} defaultValue={1} required/></Field></div>
      <fieldset><legend>AI platforms</legend><div className="checkbox-row">{Object.entries(platformNames).filter(([id]) => method !== "consumer_interface" || id !== "claude").map(([id, label]) =>
        <label key={id} className="check-label"><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" name="platforms" value={id} defaultChecked={id === "chatgpt"}/>{label}</label>)}</div></fieldset>
      <ErrorMessage error={estimate.error}/><Button disabled={estimate.isPending}><SlidersHorizontal size={16}/> Calculate credits</Button>
    </form><Card className="calculator-result">
      {estimate.isPending ? <Loading/> : !estimate.data ? <Empty title="Your estimate will appear here" description="Select your monitoring settings and calculate the credits they would use."/> :
        <><div className="calculator-metrics"><div><span>Estimated answers</span><strong>{estimate.data.answers.toLocaleString()}</strong></div><div><span>Estimated credits</span><strong>{estimate.data.credits.toLocaleString()}</strong></div></div>
          <p>{estimate.data.runs} {estimate.data.runs === 1 ? "run" : "runs"} · {estimate.data.breakdown.map(item => platformNames[item.platform] + " " + item.credits_per_answer + " credits per answer").join(" · ")}</p>
          <p>About <strong>{formatMoney(estimate.data.estimated_usd * 100)} USD</strong> worth of credits at the current rate.</p></>}
    </Card></div>
  </section>;
}
