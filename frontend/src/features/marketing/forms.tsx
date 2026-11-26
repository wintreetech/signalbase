"use client";

import { useEffect, useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import Link from "next/link";
import Script from "next/script";
import { useRef } from "react";
import { Globe2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ErrorMessage, Field, Loading } from "@/components/common";
import { api } from "@/services/api";
import type { Finding } from "@/types";

const checkerSchema = z.object({ website: z.string().min(3, "Enter a website."), brand: z.string().trim().min(1, "Enter a brand name."), email: z.string().email().or(z.literal("")), include_visibility: z.boolean() });
type Check = { id: string; status: string; data?: { score?: number; pages?: number; issues?: Finding[]; error?: string; visibility_error?: string;
  visibility?: { brand: string; method: string; provider: string; prompt: string | null; score: number | null; samples: number } } };
type Turnstile = {
  render: (element: HTMLElement, options: Record<string, unknown>) => string;
  reset: (widget: string) => void;
  remove: (widget: string) => void;
};

function Captcha({ siteKey, onToken, widget }: { siteKey: string; onToken: (token: string) => void; widget: React.RefObject<string> }) {
  const place = useRef<HTMLDivElement>(null);
  const [challenge, setChallenge] = useState<Turnstile>();
  useEffect(() => {
    if (!challenge || !place.current) return;
    const id = challenge.render(place.current, { sitekey: siteKey, action: "public_check", callback: onToken,
      "expired-callback": () => onToken(""), "error-callback": () => onToken("") });
    widget.current = id;
    return () => { challenge.remove(id); widget.current = ""; };
  }, [challenge, onToken, siteKey, widget]);
  return <><Script src="https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit" strategy="afterInteractive"
    onReady={() => setChallenge((window as typeof window & { turnstile?: Turnstile }).turnstile)}/><div ref={place}/></>;
}

export function Checker({ website }: { website: string }) {
  const { register, handleSubmit, watch, formState: { errors } } = useForm({ resolver: zodResolver(checkerSchema), defaultValues: { website, brand: "", email: "", include_visibility: false } });
  const config = useQuery({ queryKey: ["checker-config"], queryFn: () => api<{ paid_samples: boolean; captcha_site_key: string }>("/public/checks/config") });
  const [token, setToken] = useState("");
  const widget = useRef("");
  const challenge = config.data?.captcha_site_key;
  const run = useMutation({ mutationFn: (body: z.infer<typeof checkerSchema>) => api<Check>("/public/checks", "POST", { ...body, email: body.email || null, captcha_token: token || null }),
    onSettled: () => { if (widget.current) { (window as typeof window & { turnstile?: Turnstile }).turnstile?.reset(widget.current); setToken(""); } } });
  const result = useQuery({ queryKey: ["check", run.data?.id], queryFn: () => api<Check>("/public/checks/" + run.data!.id), enabled: !!run.data?.id,
    refetchInterval: query => ["complete", "failed"].includes(query.state.data?.status || "") ? false : 2200 });
  const data = result.data?.data;
  return <div className="public-form"><form className="form" onSubmit={handleSubmit(values => run.mutate(values))}>
    <Field label="Website" help={errors.website?.message}><input placeholder="example.com" {...register("website")}/></Field>
    <Field label="Brand name" help={errors.brand?.message}><input placeholder="Your brand" {...register("brand")}/></Field>
    <Field label={watch("include_visibility") ? "Business email" : "Business email (optional)"} help={errors.email?.message}><input type="email" placeholder="you@company.com" required={watch("include_visibility")} {...register("email")}/></Field>
    {config.data?.paid_samples && <label className="check-label"><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" {...register("include_visibility")}/> Include one ChatGPT visibility observation</label>}
    {challenge && <Captcha siteKey={challenge} onToken={setToken} widget={widget}/>}
    <ErrorMessage error={run.error}/><Button disabled={run.isPending || (!!challenge && !token)}><Globe2 size={17}/> Check website</Button>
  </form>
  <ErrorMessage error={result.error || data?.error}/>
  {run.data && data?.score == null && !data?.error && !result.error && <Loading label="Auditing public pages…"/>}
  {data?.score != null && <div className="checker-results"><h2>GEO readiness {data.score}/100</h2><p>{data.pages} public pages sampled.</p>
    {result.data?.status === "sampling_visibility" && <Loading label="Collecting one ChatGPT observation…"/>}
    <ErrorMessage error={data.visibility_error}/>
    {data.visibility && <div className="check-finding"><strong>Sampled visibility {data.visibility.score == null ? "unavailable" : data.visibility.score + "/100"}</strong>
      <p>{data.visibility.samples} valid ChatGPT observation · Consumer interface · {data.visibility.provider}</p><p>{data.visibility.prompt}</p></div>}
    {data.issues?.map((issue, i) => <div className="check-finding" key={i}><strong>{issue.title}</strong><p>{issue.suggestion}</p></div>)}
    <Button asChild><Link href="/register">Create a workspace</Link></Button></div>}
  </div>;
}

const contactSchema = z.object({ name: z.string().trim().min(1), email: z.string().email(), message: z.string().trim().min(10).max(3000) });
export function ContactForm() {
  const { register, handleSubmit, reset, formState: { errors } } = useForm({ resolver: zodResolver(contactSchema) });
  const [sent, setSent] = useState(false);
  const send = useMutation({ mutationFn: (data: z.infer<typeof contactSchema>) => api("/public/contact", "POST", data),
    onSuccess: () => { reset(); setSent(true); } });
  return <form className="public-form form" onSubmit={handleSubmit(data => send.mutate(data))}>
    <Field label="Name" help={errors.name?.message}><input autoComplete="name" {...register("name")}/></Field>
    <Field label="Email" help={errors.email?.message}><input type="email" autoComplete="email" {...register("email")}/></Field>
    <Field label="How can we help?" help={errors.message?.message}><textarea rows={5} {...register("message")}/></Field>
    <ErrorMessage error={send.error}/>{sent && <p role="status">Your message has been received.</p>}
    <Button disabled={send.isPending}>Send message</Button>
  </form>;
}
