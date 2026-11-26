"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Activity, ShieldCheck } from "lucide-react";
import { ErrorMessage, Field, Loading, Logo } from "@/components/common";
import { Button } from "@/components/ui/button";
import { rememberWorkspace } from "@/features/workspace/context";
import { api, setCsrf } from "@/services/api";
import { useSession } from "@/hooks/use-data";
import type { User } from "@/types";

export const authPages = {
  login: { title: "Welcome back", description: "Sign in to your Signalbase workspace.", button: "Sign in" },
  register: { title: "Create your account", description: "Start tracking your brand’s AI visibility.", button: "Create account" },
  "forgot-password": { title: "Reset your password", description: "We’ll send an account recovery link to your email.", button: "Send reset link" },
  "reset-password": { title: "Choose a new password", description: "Use at least 12 characters for your new password.", button: "Save password" },
  "verify-email": { title: "Verify your email", description: "Confirm the address associated with your account.", button: "Verify email" },
  invite: { title: "Join a workspace", description: "Accept the invitation with the account that received it.", button: "Accept invitation" },
};
type Mode = keyof typeof authPages;
type Values = { name: string; email: string; password: string };
const schemaFor = (mode: Mode) => z.object({
  name: mode === "register" ? z.string().trim().min(1, "Enter your name.") : z.string(),
  email: ["login", "register", "forgot-password"].includes(mode) ? z.string().email("Enter a valid email address.") : z.string(),
  password: mode === "login" ? z.string().min(1, "Enter your password.") : ["register", "reset-password"].includes(mode) ?
    z.string().min(12, "Use at least 12 characters.").max(128) : z.string(),
});

function localDestination(value: string | null) {
  if (!value?.startsWith("/")) return "";
  const base = "https://signalbase.invalid";
  try {
    const url = new URL(value, base);
    return url.origin === base && !url.pathname.startsWith("//") ? url.pathname + url.search + url.hash : "";
  } catch {
    return "";
  }
}

export function AuthForm({ mode }: { mode: Mode }) {
  const router = useRouter();
  const query = useSearchParams();
  const client = useQueryClient();
  const session = useSession();
  const token = query.get("token") || "";
  const inviteUrl = "/invite?token=" + encodeURIComponent(token);
  const destination = localDestination(query.get("next"));
  const continueQuery = destination ? "?next=" + encodeURIComponent(destination) : "";
  const config = authPages[mode];
  const switchAccount = useMutation({ mutationFn: () => api("/auth/logout", "POST"), onSuccess: () => {
    setCsrf("");
    client.clear();
    router.replace("/login?next=" + encodeURIComponent(inviteUrl));
  } });
  const { register, handleSubmit, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schemaFor(mode)), defaultValues: { name: "", email: "", password: "" },
  });
  const mutation = useMutation({ mutationFn: async (values: Values) => {
    if (mode === "login") {
      const user = await api<User>("/auth/login", "POST", { email: values.email, password: values.password });
      setCsrf(user.csrf);
      client.setQueryData(["session"], user);
      router.replace(destination || "/dashboard");
      return;
    }
    if (mode === "register") {
      await api("/auth/register", "POST", values);
      router.replace("/login?registered=1" + (destination ? "&next=" + encodeURIComponent(destination) : ""));
      return;
    }
    if (mode === "invite") {
      const accepted = await api<{ organization_id: string }>("/auth/accept-invitation", "POST", { token });
      rememberWorkspace(accepted.organization_id);
      await client.invalidateQueries();
      router.replace("/dashboard/projects");
      return;
    }
    const body = mode === "forgot-password" ? { email: values.email } :
      mode === "reset-password" ? { token, password: values.password } : { token };
    await api("/auth/" + mode, "POST", body);
  } });
  const needsToken = ["reset-password", "verify-email", "invite"].includes(mode);
  const showEmail = ["login", "register", "forgot-password"].includes(mode);
  const showPassword = ["login", "register", "reset-password"].includes(mode);
  return <main className="auth-layout"><div className="auth-work"><Logo/><div className="auth-content"><h1>{config.title}</h1><p>{config.description}</p>
    {mode === "login" && query.get("registered") && <div className="notice" role="status">Account created. Sign in to continue.</div>}
    {mode === "invite" && token && session.isPending ? <Loading label="Checking your session…"/> :
      mode === "invite" && token && session.error ? <><ErrorMessage error={session.error}/><Button onClick={() => session.refetch()}>Try again</Button></> :
      mode === "invite" && !session.data && token ? <div className="auth-invite"><Button asChild><Link href={"/login?next=" + encodeURIComponent(inviteUrl)}>Sign in to accept</Link></Button><Link href={"/register?next=" + encodeURIComponent(inviteUrl)}>Create an account</Link></div> :
      <form className="form" onSubmit={handleSubmit(data => mutation.mutate(data))}>
      {mode === "register" && <Field label="Full name" help={errors.name?.message}><input autoComplete="name" {...register("name")}/></Field>}
      {showEmail && <Field label="Email address" help={errors.email?.message}><input type="email" placeholder="you@company.com" autoComplete="email" {...register("email")}/></Field>}
      {showPassword && <Field label="Password" help={errors.password?.message}><input type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} {...register("password")}/></Field>}
      {mode === "invite" && token && session.data && <div><p>Signed in as <strong>{session.data.email}</strong>.</p>
        <Button type="button" size="small" variant="secondary" disabled={switchAccount.isPending || mutation.isPending} onClick={() => switchAccount.mutate()}>Use a different account</Button></div>}
      {needsToken && !token && <ErrorMessage error="This link is missing its account token."/>}
      <ErrorMessage error={mutation.error || switchAccount.error}/>
      {mutation.isSuccess && mode === "forgot-password" && <div className="notice" role="status">If the account exists, a reset link has been requested.</div>}
      {mutation.isSuccess && ["reset-password", "verify-email"].includes(mode) && <div className="notice" role="status">Success. <Link href="/login">Sign in</Link> to continue.</div>}
      {mode === "login" && <Link className="form-link" href="/forgot-password">Forgot password?</Link>}
      <Button disabled={mutation.isPending || switchAccount.isPending || (needsToken && !token)}>{mutation.isPending ? "Working…" : config.button}</Button>
    </form>}
    {mode === "login" ? <p className="auth-switch">New to Signalbase? <Link href={"/register" + continueQuery}>Create an account</Link></p> :
      mode === "register" ? <p className="auth-switch">Already registered? <Link href={"/login" + continueQuery}>Sign in</Link></p> :
      mode !== "invite" && <p className="auth-switch"><Link href="/login">Back to sign in</Link></p>}
  </div><div className="auth-foot"><Link href="/privacy">Privacy</Link><Link href="/terms">Terms</Link></div></div>
  <div className="auth-art"><div><span className="auth-icon"><Activity size={34}/></span><h2>See your brand<br/>in the answer.</h2><p>AI visibility, citations, and competitive insights from a single workspace.</p></div><span className="auth-evidence"><ShieldCheck size={18}/> Evidence from collected answers</span></div></main>;
}
