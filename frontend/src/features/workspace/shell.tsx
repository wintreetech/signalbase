"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Activity, AudioLines, Bell, Building2, ChartNoAxesCombined, ChevronDown, CircleHelp, ClipboardList, Coins, Compass, CreditCard, FileText, FolderKanban, Globe2, Layers, LayoutDashboard, Link2, LogOut, Menu, MessagesSquare, PanelLeftClose, PanelLeftOpen, Play, Radar, ScanLine, Search, Settings, Sparkles, Tags, Target, Timer, Users, X } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Dialog, Empty, ErrorMessage, Loading, Logo } from "@/components/common";
import { useData, useSession } from "@/hooks/use-data";
import { api, setCsrf } from "@/services/api";
import { dateLabel, human } from "@/lib/utils";
import type { Organization, Project } from "@/types";
import { type Filters, type RunOption, rememberWorkspace, useAction, WorkspaceContext } from "./context";
import { RunDialog } from "./run-dialog";
import { ThemeToggle } from "@/features/commerce/preferences";
import type { Billing } from "@/features/commerce/types";
import { WorkspaceTour } from "@/features/guidance/tour";

const groups: { label: string; links: [string, string, LucideIcon][] }[] = [
  { label: "Workspace", links: [["overview", "Overview", LayoutDashboard], ["projects", "Projects", FolderKanban], ["onboarding", "Guided setup", Compass]] },
  { label: "AI intelligence", links: [["visibility", "AI visibility", Radar], ["platforms", "AI platforms", Globe2], ["prompts", "Prompts", MessagesSquare], ["topics", "Topics", Tags], ["competitors", "Competitors", Target], ["citations", "Citations", Link2], ["responses", "AI responses", ClipboardList], ["sentiment", "Sentiment", AudioLines]] },
  { label: "Optimization", links: [["website-audit", "Website audit", ScanLine], ["recommendations", "Recommendations", Sparkles], ["content-opportunities", "Content opportunities", Layers]] },
  { label: "Management", links: [["monitoring", "Monitoring", Timer], ["reports", "Reports", FileText], ["credits", "Credit wallet", Coins], ["team", "Team", Users], ["settings", "Settings", Settings]] },
];
const initialFilters: Filters = { platform: "", method: "model_api", start: "", end: "", country: "", language: "" };
type Notification = { id: string; title: string; text: string; date: string; unread: boolean; path: string; project_id: string | null };

export function WorkspaceShell({ children }: { children: React.ReactNode }) {
  const session = useSession();
  const pathname = usePathname(), router = useRouter(), client = useQueryClient();
  const orgs = useData<Organization[]>(session.data ? "/organizations" : null);
  const list = useData<Project[]>(session.data ? "/projects" : null);
  const [selected, setSelected] = useState("");
  const [filters, setFilters] = useState<Filters>(initialFilters);
  const [mobile, setMobile] = useState(false);
  const [compact, setCompact] = useState(false);
  const [selectedOrg, setSelectedOrg] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [option, setOption] = useState<RunOption>();
  const [notices, showNotices] = useState(false);
  const organizations = orgs.data || [];
  const allProjects = list.data || [];
  const selectedOrganization = organizations.find(org => org.id === selectedOrg) || organizations.find(org => org.id === allProjects.find(item => item.id === selected)?.org_id);
  const projects = selectedOrganization ? allProjects.filter(item => item.org_id === selectedOrganization.id) : allProjects;
  const current = projects.find(entry => entry.id === selected) || projects[0];
  const details = useData<Project>(current ? "/projects/" + current.id : null);
  const project = details.data || current;
  const organization = selectedOrganization || organizations.find(org => org.id === project?.org_id) || organizations[0];
  const billing = useData<Billing>(organization && session.data ? "/billing/workspaces/" + organization.id : null);
  const noticePath = organization ? "/workspaces/" + organization.id + "/notifications" : "";
  const notifications = useData<{ items: Notification[]; unread: number }>(noticePath || null, notices ? 8000 : 20000);
  const markRead = useAction(() => api(noticePath + "/read", "POST"));
  useEffect(() => {
    setSelected(window.localStorage.getItem("signalbase-project") || "");
    setSelectedOrg(window.localStorage.getItem("signalbase-workspace") || "");
    setCompact(window.localStorage.getItem("signalbase-compact") === "true");
    const keys = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") { event.preventDefault(); setSearchOpen(true); }
    };
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  }, []);
  useEffect(() => { if (session.data === null) router.replace("/login?next=" + encodeURIComponent(pathname + window.location.search)); }, [session.data, pathname, router]);

  const logout = useAction(() => api("/auth/logout", "POST"), undefined, () => {
    setCsrf(""); client.clear(); router.replace("/login");
  });

  if (session.isPending || (session.data && (orgs.isPending || list.isPending))) return <main className="full-state"><Loading label="Loading workspace…"/></main>;
  if (session.error || orgs.error || list.error) return <main className="full-state"><ErrorMessage error={session.error || orgs.error || list.error}/><Button onClick={() => { session.refetch(); orgs.refetch(); list.refetch(); }}>Try again</Button></main>;
  if (!session.data) return <main className="full-state"><Loading label="Redirecting to sign in…"/></main>;
  const user = session.data;
  const selectProject = (id: string) => { setSelected(id); setSelectedOrg(allProjects.find(item => item.id === id)?.org_id || ""); window.localStorage.setItem("signalbase-project", id); window.localStorage.removeItem("signalbase-workspace"); setFilters(initialFilters); setOption(undefined); };
  const selectWorkspace = (id: string) => { setSelectedOrg(id); setSelected(""); rememberWorkspace(id); setFilters(initialFilters); setOption(undefined); };
  const section = pathname.split("/")[2] || "overview";
  const currentLabel = groups.flatMap(group => group.links).find(link => link[0] === section)?.[1] || "Overview";
  const value = { user, organizations, projects: allProjects, organization, project, filters, setFilters, selectProject, selectWorkspace,
    run: (runOption: RunOption = {}) => setOption(runOption) };
  return <WorkspaceContext.Provider value={value}>
    <div className={compact ? "workspace compact-sidebar" : "workspace"}><aside className={mobile ? "sidebar mobile-open" : "sidebar"}>
      <div className="sidebar-header"><Logo href="/dashboard"/><Button className="mobile-only" variant="ghost" size="icon" onClick={() => setMobile(false)} aria-label="Close navigation"><X size={20}/></Button></div>
      <div className={organization ? "workspace-name workspace-switcher is-selectable" : "workspace-name workspace-switcher"} title={organization?.name}>
        <span className="workspace-mark" aria-hidden="true"><Building2 size={17}/></span>
        <div className="workspace-switcher-copy" aria-hidden={organization ? true : undefined}>
          <strong>{organization?.name || "Your workspace"}</strong>
          <small>{organization ? billing.data?.plan_name || "Workspace" : "No workspace yet"}</small>
        </div>
        {organization && <>
          <ChevronDown className="workspace-switcher-chevron" size={17} aria-hidden="true"/>
          <select className="select workspace-switcher-control" aria-label="Workspace" value={organization.id} onChange={event => selectWorkspace(event.target.value)}>
            {organizations.map(org => <option key={org.id} value={org.id}>{org.name}</option>)}
          </select>
        </>}
      </div>
      <nav aria-label="Workspace navigation">{groups.map(group => <div className="nav-group" key={group.label}><span>{group.label}</span>{group.links.map(([slug, label, Icon]) =>
        <Link className={section === slug ? "selected" : ""} aria-current={section === slug ? "page" : undefined} aria-label={label} title={label} href={"/dashboard/" + slug} key={slug} onClick={() => setMobile(false)}><Icon size={17}/><span>{label}</span></Link>)}</div>)}</nav>
      <div className="sidebar-bottom">{user.super_admin && <Link href="/admin"><Settings size={16}/> Administration</Link>}<Link href="/contact"><CircleHelp size={16}/> Help and contact</Link></div>
    </aside>
    <div className="workspace-body"><header className="workspace-header">
      <div className="workspace-breadcrumb"><Button className="mobile-only" variant="ghost" size="icon" onClick={() => setMobile(true)} aria-label="Open navigation"><Menu size={21}/></Button>
        <Button className="desktop-collapse" variant="ghost" size="icon" aria-label={compact ? "Expand sidebar" : "Collapse sidebar"} onClick={() => { setCompact(!compact); window.localStorage.setItem("signalbase-compact", String(!compact)); }}>{compact ? <PanelLeftOpen size={18}/> : <PanelLeftClose size={18}/>}</Button>
        <span>Workspace</span><span className="crumb-slash">/</span><strong>{currentLabel}</strong></div>
      <div className="workspace-controls">
        {projects.length > 0 && <label className="project-select"><FolderKanban size={16}/><span className="sr-only">Current project</span><select className="select select-sm" value={current?.id || ""} onChange={e => selectProject(e.target.value)}>{projects.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
        <Button variant="ghost" size="icon" onClick={() => { setSearch(""); setSearchOpen(true); }} aria-label="Search workspace"><Search size={18}/></Button>
        {billing.data && <Link className="wallet-chip" href="/dashboard/credits" aria-label={billing.data.wallet.available + " credits available"}><Coins size={15}/><span>{billing.data.wallet.available.toLocaleString()} credits</span></Link>}
        <ThemeToggle/>
        <WorkspaceTour key={user.id} compact account={user}/>
        <Button className="notification-toggle" variant="ghost" size="icon" onClick={() => showNotices(true)} aria-label="Workspace notifications"><Bell size={19}/>{!!notifications.data?.unread && <i aria-label={notifications.data.unread + " unread"}/>}</Button>
        {project && project.role && project.role !== "viewer" && <Button size="small" aria-label="Run analysis" onClick={() => setOption({})}><Play size={14}/> <span className="run-label">Run analysis</span></Button>}
        <details className="profile-menu"><summary aria-label="Account menu"><span className="avatar">{user.name[0]?.toUpperCase()}</span><ChevronDown size={13}/></summary><div><strong>{user.name}</strong><small>{user.email}</small><Link href="/dashboard/settings"><Settings size={15}/> Account settings</Link><button disabled={logout.isPending} onClick={() => logout.mutate()}><LogOut size={15}/> Sign out</button><ErrorMessage error={logout.error}/></div></details>
      </div>
    </header><main className="workspace-main">{children}</main></div>
    </div>
    {option && project && <RunDialog project={project} option={option} initialMethod={filters.method} onClose={() => setOption(undefined)}/>}
    {searchOpen && <Dialog title="Search workspace" onClose={() => setSearchOpen(false)}><input className="command-search" type="search" placeholder="Search pages and projects" aria-label="Search pages and projects" autoFocus value={search} onChange={event => setSearch(event.target.value)}/>
      <div className="command-results">{groups.flatMap(group => group.links).filter(([, label]) => label.toLowerCase().includes(search.toLowerCase())).slice(0, 10).map(([slug, label, Icon]) =>
        <Link href={"/dashboard/" + slug} key={slug} onClick={() => { setSearchOpen(false); setMobile(false); }}><Icon size={16}/>{label}</Link>)}
        {search && allProjects.filter(item => item.name.toLowerCase().includes(search.toLowerCase())).slice(0, 6).map(item =>
          <Link href="/dashboard/overview" key={item.id} onClick={() => { selectProject(item.id); setSearchOpen(false); }}><FolderKanban size={16}/>{item.name}</Link>)}</div>
    </Dialog>}
    {notices && <Dialog title="Workspace notifications" onClose={() => showNotices(false)}>
      <ErrorMessage error={notifications.error || markRead.error}/>{notifications.isFetching && !notifications.data && organization && <Loading/>}
      {!notifications.data?.items.length ? <Empty title="No workspace notifications"/> : <div className="activity-list notifications-list">{notifications.data.items.map(item =>
        <Link href={item.path} key={item.id} onClick={() => { if (item.project_id) selectProject(item.project_id); showNotices(false); }}>
          <Activity size={16}/><span><strong>{item.title}</strong><small>{item.text}</small></span><small>{dateLabel(item.date)}{item.unread ? " · New" : ""}</small></Link>)}</div>}
      {!!notifications.data?.unread && <Button variant="secondary" disabled={markRead.isPending} onClick={() => markRead.mutate()}>Mark all as read</Button>}
    </Dialog>}
  </WorkspaceContext.Provider>;
}

