"use client";

import Link from "next/link";
import { useState } from "react";
import { Building2, FolderKanban, Globe2, Plus, ScanLine } from "lucide-react";
import { Badge, Card, Dialog, Empty, ErrorMessage, Field, Heading } from "@/components/common";
import { Button } from "@/components/ui/button";
import { platformNames } from "@/lib/utils";
import { api } from "@/services/api";
import type { Organization, Platform, Project } from "@/types";
import { useAction, useWorkspace } from "./context";

const split = (value: FormDataEntryValue | null) => String(value || "").split(",").map(part => part.trim()).filter(Boolean);
const platforms: Platform[] = ["chatgpt", "claude", "gemini"];

export function ProjectForm({ organization, edit, onSuccess }: { organization: Organization; edit?: Project; onSuccess: (project: Project) => void }) {
  const action = useAction((data: FormData) => api<Project>(edit ? "/projects/" + edit.id : "/organizations/" + organization.id + "/projects", edit ? "PATCH" : "POST", {
    name: data.get("name"), website: data.get("website"), brand: data.get("brand"), aliases: split(data.get("aliases")),
    industry: data.get("industry"), category: data.get("category"), audience: data.get("audience"), products: split(data.get("products")),
    country: data.get("country"), language: data.get("language"), platforms: data.getAll("platforms"),
  }), edit ? "Project updated." : "Project created.", onSuccess);
  return <form className="form" onSubmit={event => { event.preventDefault(); action.mutate(new FormData(event.currentTarget)); }}>
    <div className="form-grid"><Field label="Project name"><input required name="name" maxLength={120} placeholder="Market visibility" defaultValue={edit?.name}/></Field>
      <Field label="Brand name"><input required name="brand" maxLength={120} placeholder="Your brand" defaultValue={edit?.brand}/></Field></div>
    <Field label="Website URL"><input required name="website" placeholder="example.com" defaultValue={edit?.website}/></Field>
    <Field label="Brand aliases" help="Separate aliases with commas."><input name="aliases" placeholder="Alternative name, Product brand" defaultValue={edit?.aliases.join(", ")}/></Field>
    <div className="form-grid"><Field label="Industry"><input name="industry" placeholder="B2B software" defaultValue={edit?.industry}/></Field><Field label="Business category"><input name="category" placeholder="CRM software" defaultValue={edit?.category}/></Field>
      <Field label="Target audience"><input name="audience" placeholder="Small businesses" defaultValue={edit?.audience}/></Field><Field label="Products and services"><input name="products" placeholder="Separate with commas" defaultValue={edit?.products.join(", ")}/></Field>
      <Field label="Target country"><input required name="country" defaultValue={edit?.country || "India"}/></Field><Field label="Language code"><input required name="language" defaultValue={edit?.language || "en"}/></Field></div>
    <fieldset><legend>AI platforms</legend><div className="checkbox-row">{platforms.filter(platform => organization.platform_access.includes(platform)).map(platform =>
      <label key={platform} className="check-label"><input className="checkbox checkbox-primary checkbox-sm" name="platforms" type="checkbox" value={platform} defaultChecked={!edit || edit.platforms.includes(platform)}/>{platformNames[platform]}</label>)}</div></fieldset>
    <ErrorMessage error={action.error}/><Button disabled={action.isPending}>{edit ? "Save project" : "Create project"}</Button>
  </form>;
}

export function Projects() {
  const { organizations, projects, selectProject, selectWorkspace, organization } = useWorkspace();
  const [orgDialog, showOrg] = useState(false);
  const [projectDialog, showProject] = useState(false);
  const [orgId, setOrgId] = useState("");
  const [edit, setEdit] = useState<Project>();
  const [archive, setArchive] = useState<Project>();
  const adminOrgs = organizations.filter(org => org.role === "admin" && !org.suspended);
  const org = adminOrgs.find(item => item.id === orgId) || adminOrgs.find(item => item.id === organization?.id) || adminOrgs[0];
  const visibleProjects = organization ? projects.filter(project => project.org_id === organization.id) : projects;
  const addOrg = useAction((name: string) => api<Organization>("/organizations", "POST", { name }), "Workspace created.",
    value => { showOrg(false); setOrgId(value.id); selectWorkspace(value.id); });
  const drop = useAction((id: string) => api("/projects/" + id, "DELETE"), "Project archived.", () => setArchive(undefined));
  return <><Heading title="Projects" text="Set up brands, markets, and AI platforms for monitoring." action={<div className="button-row">
      <Button variant="secondary" onClick={() => showOrg(true)}><Building2 size={16}/> New organization</Button>
      {adminOrgs.length > 0 && <Button onClick={() => { setOrgId(organization?.id || ""); setEdit(undefined); showProject(true); }}><Plus size={16}/> New project</Button>}</div>}/>
    {!organizations.length && <Card><Empty title="Create your first organization" description="An organization owns your projects, team roles, and usage allowances." action={<Button onClick={() => showOrg(true)}>Create organization</Button>}/></Card>}
    {organization && !visibleProjects.length && <Card>{organization.role === "admin" ?
      <Empty title="No projects yet" description="Add your brand’s website and define the markets and AI platforms to track."
        action={<Button onClick={() => { setOrgId(organization.id); setEdit(undefined); showProject(true); }}>Create first project</Button>}/> :
      <Empty title="No project access yet" description="Ask a workspace admin to assign you a project."/>}</Card>}
    <div className="project-grid">{visibleProjects.map(project => {
      const owner = organizations.find(org => org.id === project.org_id);
      return <Card key={project.id}><div className="project-card-top"><span className="feature-icon indigo"><FolderKanban size={22}/></span><Badge>{owner?.name}</Badge></div><h2>{project.name}</h2><p><Globe2 size={15}/> {project.domain}</p>
        <div className="checkbox-row">{project.platforms.map(platform => <Badge key={platform} tone="purple">{platformNames[platform]}</Badge>)}</div>
        <div className="button-row"><Button asChild size="small" onClick={() => selectProject(project.id)}><Link href="/dashboard/overview">Open overview</Link></Button>
          <Button asChild variant="secondary" size="small" onClick={() => selectProject(project.id)}><Link href="/dashboard/website-audit"><ScanLine size={15}/> Website audit</Link></Button>
          {owner?.role === "admin" && <><Button variant="ghost" size="small" onClick={() => { setOrgId(owner.id); setEdit(project); showProject(true); }}>Edit</Button><Button variant="ghost" size="small" onClick={() => setArchive(project)}>Archive</Button></>}
        </div></Card>;
    })}</div>
    {orgDialog && <Dialog title="New organization" onClose={() => showOrg(false)}><form className="form" onSubmit={e => { e.preventDefault(); addOrg.mutate(String(new FormData(e.currentTarget).get("name"))); }}><Field label="Organization name"><input required name="name" maxLength={120} placeholder="Your company or agency"/></Field><ErrorMessage error={addOrg.error}/><Button disabled={addOrg.isPending}>Create organization</Button></form></Dialog>}
    {projectDialog && org && <Dialog title={edit ? "Edit project" : "New project"} onClose={() => showProject(false)}>
      {!edit && <Field label="Organization"><select value={org.id} onChange={e => setOrgId(e.target.value)}>{adminOrgs.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></Field>}
      <ProjectForm key={org.id} organization={org} edit={edit} onSuccess={project => { selectProject(project.id); showProject(false); }}/>
    </Dialog>}
    {archive && <Dialog title="Archive project" onClose={() => setArchive(undefined)}><p>Archive {archive.name} and remove it from the active workspace?</p><ErrorMessage error={drop.error}/><Button variant="danger" disabled={drop.isPending} onClick={() => drop.mutate(archive.id)}>Archive project</Button></Dialog>}
  </>;
}
