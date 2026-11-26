"use client";

import { useState } from "react";
import { Badge, Card, DataTable, ErrorMessage, Field, Heading } from "@/components/common";
import { Button } from "@/components/ui/button";
import { useData } from "@/hooks/use-data";
import { dateLabel, dollars } from "@/lib/utils";
import { api } from "@/services/api";
import type { Session } from "@/types";
import { currencies, usePreferences, type Theme } from "@/features/commerce/preferences";
import { useAction, useWorkspace } from "./context";

export function Settings() {
  const { user, organization, project } = useWorkspace();
  const preferences = usePreferences();
  const savePreferences = useAction((form: FormData) => preferences.save({
    currency: String(form.get("currency")), language: String(form.get("language")), theme: form.get("theme") as Theme,
  }), "Preferences saved.");
  const [logo, setLogo] = useState<string | null>(null);
  const [logoError, setLogoError] = useState("");
  const sessions = useData<Session[]>("/auth/sessions");
  const profile = useAction((name: string) => api("/users/me", "PATCH", { name }), "Profile updated.");
  const password = useAction((body: FormData) => api("/auth/change-password", "POST", { current_password: body.get("current"), new_password: body.get("next") }), "Password changed. Other sessions were revoked.");
  const email = useAction(() => api("/auth/send-verification", "POST"), "Verification email requested.");
  const revoke = useAction((id: string) => api("/auth/sessions/" + id, "DELETE"), "Session revoked.");
  const org = useAction((name: string) => api("/organizations/" + organization!.id, "PATCH", { name }), "Organization updated.");
  const branding = useAction((image: string | null) => api("/organizations/" + organization!.id + "/branding", "PUT", { logo: image }), "Report branding updated.", () => setLogo(null));
  const budget = useAction((limit: string) => api("/settings/projects/" + project!.id + "/budget", "PATCH", { monthly_limit_usd: limit === "" ? null : Number(limit) }), "Project budget updated.");
  return <><Heading title="Settings" text="Manage your account, sessions, and workspace preferences."/>
    <Card title="Display preferences"><form className="form" key={preferences.currency + preferences.theme + preferences.language} onSubmit={event => {
      event.preventDefault(); savePreferences.mutate(new FormData(event.currentTarget));
    }}><div className="form-grid">
      <Field label="Display currency"><select name="currency" defaultValue={preferences.currency}>{Object.entries(currencies).map(([code, name]) => <option key={code} value={code}>{code} · {name}</option>)}</select></Field>
      <Field label="Theme"><select name="theme" defaultValue={preferences.theme}><option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option></select></Field>
      <Field label="Preferred language"><input name="language" defaultValue={preferences.language} pattern="[a-z]{2,3}(-[A-Za-z0-9]{2,8})?" required/></Field>
    </div><ErrorMessage error={savePreferences.error}/><Button disabled={savePreferences.isPending}>Save display preferences</Button></form></Card>
    <div className="dashboard-grid equal"><Card title="Account profile"><form className="form" onSubmit={e => { e.preventDefault(); profile.mutate(String(new FormData(e.currentTarget).get("name"))); }}>
      <Field label="Name"><input required name="name" maxLength={120} defaultValue={user.name}/></Field><Field label="Email"><input readOnly value={user.email}/></Field>
      <div className="button-row"><Button disabled={profile.isPending}>Save profile</Button>{!user.verified && <Button variant="secondary" type="button" disabled={email.isPending} onClick={() => email.mutate()}>Verify email</Button>}</div>
      <ErrorMessage error={profile.error || email.error}/></form></Card>
    <Card title="Change password"><form className="form" onSubmit={e => { e.preventDefault(); const form = e.currentTarget; password.mutate(new FormData(form), { onSuccess: () => form.reset() }); }}>
      <Field label="Current password"><input name="current" required type="password" autoComplete="current-password"/></Field>
      <Field label="New password" help="Use at least 12 characters."><input name="next" minLength={12} maxLength={128} required type="password" autoComplete="new-password"/></Field>
      <ErrorMessage error={password.error}/><Button disabled={password.isPending}>Change password</Button></form></Card></div>
    <Card title="Active sessions"><ErrorMessage error={sessions.error || revoke.error}/><DataTable rows={sessions.data || []} columns={[
      { accessorKey: "created_at", header: "Started", cell: ({ row }) => dateLabel(row.original.created_at) },
      { accessorKey: "expires_at", header: "Expires", cell: ({ row }) => dateLabel(row.original.expires_at) },
      { id: "revoke", header: "Session", cell: ({ row }) => row.original.current ? <Badge tone="purple">Current session</Badge> : <Button variant="secondary" size="small" onClick={() => revoke.mutate(row.original.id)}>Revoke</Button> },
    ]}/></Card>
    {organization?.role === "admin" && <Card title="Organization"><form className="form" key={organization.id} onSubmit={e => { e.preventDefault(); org.mutate(String(new FormData(e.currentTarget).get("name"))); }}>
      <Field label="Organization name"><input required name="name" defaultValue={organization.name}/></Field>
      <p className="subtle">{organization.tier} tier · {organization.project_limit} projects · {organization.monthly_execution_limit} monthly executions</p>
      <ErrorMessage error={org.error}/><Button disabled={org.isPending}>Save organization</Button></form>
      <form className="form" onSubmit={e => { e.preventDefault(); if (logo) branding.mutate(logo); }}>
        <Field label="PDF report logo" help="PNG or JPEG up to 256 KB and 1,600 pixels on each side."><input type="file" accept="image/png,image/jpeg" onChange={e => {
          setLogo(null); setLogoError("");
          const file = e.target.files?.[0];
          if (!file) return;
          if (file.size > 256000) { setLogoError("Choose an image smaller than 256 KB."); return; }
          const reader = new FileReader();
          reader.onload = () => setLogo(String(reader.result).split(",", 2)[1] || null);
          reader.onerror = () => setLogoError("The image could not be read.");
          reader.readAsDataURL(file);
        }}/></Field>
        <ErrorMessage error={logoError || branding.error}/>
        <div className="button-row"><Button disabled={!logo || branding.isPending}>Save report logo</Button>
          {organization.has_logo && <Button type="button" variant="secondary" disabled={branding.isPending} onClick={() => branding.mutate(null)}>Remove report logo</Button>}</div>
      </form></Card>}
    {project?.role === "admin" && <Card title="Project budget"><form className="form" key={project.id} onSubmit={e => { e.preventDefault(); budget.mutate(String(new FormData(e.currentTarget).get("limit"))); }}>
      <Field label="Monthly ceiling in USD" help="Leave blank to use organization and global limits."><input type="number" name="limit" step="0.000001" min={0} defaultValue={project.monthly_limit_usd ?? ""}/></Field>
      <p className="subtle">Current project ceiling {dollars(project.monthly_limit_usd)}</p><ErrorMessage error={budget.error}/><Button disabled={budget.isPending}>Save project budget</Button></form></Card>}
  </>;
}
