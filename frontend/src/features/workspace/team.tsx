"use client";

import Link from "next/link";
import { useState } from "react";
import { Copy, MailPlus, Users } from "lucide-react";
import { Badge, Card, DataTable, Dialog, Empty, ErrorMessage, Field, Heading, Loading } from "@/components/common";
import { Button } from "@/components/ui/button";
import { useData } from "@/hooks/use-data";
import { dateLabel } from "@/lib/utils";
import { api } from "@/services/api";
import type { Member, Organization, Project, Role } from "@/types";
import { useAction, useWorkspace } from "./context";

type PendingInvitation = { id: string; email: string; role: Role; project_ids: string[]; expires_at: string };
type InvitationLink = { accept_url: string; smtp_configured: boolean };
type InvitationDraft = Pick<PendingInvitation, "email" | "role" | "project_ids">;

const roles = { admin: "Admin", member: "Member", viewer: "Viewer" } as const;
const roleOptions = Object.entries(roles).map(([value, label]) => <option key={value} value={value}>{label}</option>);

export function Team() {
  const { organization, organizations, projects, selectWorkspace } = useWorkspace();
  if (!organization) return <><Heading title="Team" text="Invite people and choose which projects they can access."/>
    <Card><Empty title="Create a workspace to invite collaborators" action={<Button asChild><Link href="/dashboard/onboarding">Start guided setup</Link></Button>}/></Card>
  </>;
  return <WorkspaceTeam key={organization.id} org={organization} projects={projects.filter(project => project.org_id === organization.id)}
    organizationPicker={organizations.length > 1 && <Field label="Organization"><select value={organization.id} onChange={event => selectWorkspace(event.target.value)}>
      {organizations.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
    </select></Field>}/>;
}

function WorkspaceTeam({ org, projects, organizationPicker }: { org: Organization; projects: Project[]; organizationPicker: React.ReactNode }) {
  const canManage = org.role === "admin" && !org.suspended;
  const path = "/organizations/" + org.id;
  const members = useData<Member[]>(path + "/members");
  const invitations = useData<PendingInvitation[]>(canManage ? path + "/invitations" : null);
  const [draft, setDraft] = useState<InvitationDraft>();
  const [replacing, setReplacing] = useState(false);
  const [assigned, setAssigned] = useState<Member>();
  const [removing, setRemoving] = useState<Member>();
  const [revoking, setRevoking] = useState<PendingInvitation>();
  const updateRole = useAction(({ member, role }: { member: Member; role: Role }) => api(path + "/members/" + member.id, "PATCH", { role }), "Role updated.");
  const remove = useAction((member: Member) => api(path + "/members/" + member.id, "DELETE"), "Team member removed.", () => setRemoving(undefined));
  const grant = useAction(({ member, ids }: { member: Member; ids: string[] }) => api(path + "/members/" + member.id + "/projects", "PUT", { project_ids: ids }),
    "Project access updated.", () => setAssigned(undefined));
  const revoke = useAction((row: PendingInvitation) => api(path + "/invitations/" + row.id, "DELETE"), "Invitation revoked.", () => setRevoking(undefined));
  const adminCount = members.data?.filter(member => member.role === "admin").length;
  return <>
    <Heading title="Team" text="Invite people and choose which projects they can access." action={canManage &&
      <Button onClick={() => { setReplacing(false); setDraft({ email: "", role: "member", project_ids: [] }); }}><MailPlus size={17}/> Invite member</Button>}/>
    <Card title="Workspace members" icon={Users} action={organizationPicker}>
      <ErrorMessage error={members.error || updateRole.error}/>
      {members.isPending ? <Loading/> : members.data && <DataTable rows={members.data} empty="No workspace members" columns={[
        { accessorKey: "name", header: "Name" }, { accessorKey: "email", header: "Email" },
        { accessorKey: "role", header: "Role", cell: ({ row }) => canManage && (row.original.role !== "admin" || adminCount !== 1) ?
          <select className="select select-sm" aria-label={"Role for " + row.original.name} disabled={updateRole.isPending} value={row.original.role}
            onChange={event => updateRole.mutate({ member: row.original, role: event.target.value as Role })}>{roleOptions}</select> : <Badge>{row.original.role}</Badge> },
        { id: "projects", header: "Projects", cell: ({ row }) => row.original.role === "admin" ? "All" : row.original.projects.length },
        { id: "actions", header: "Actions", cell: ({ row }) => canManage ? <div className="button-row">
          {row.original.role !== "admin" && <Button variant="ghost" size="small" onClick={() => { grant.reset(); setAssigned(row.original); }}>Assign projects</Button>}
          {(row.original.role !== "admin" || adminCount !== 1) && <Button variant="ghost" size="small" onClick={() => { remove.reset(); setRemoving(row.original); }}>Remove</Button>}
        </div> : null },
      ]}/>}
    </Card>
    {canManage && <Card title="Pending invitations">
      <ErrorMessage error={invitations.error}/>
      {invitations.isPending ? <Loading/> : invitations.data && <DataTable rows={invitations.data} empty="No pending invitations" columns={[
        { accessorKey: "email", header: "Email" },
        { accessorKey: "role", header: "Role", cell: ({ row }) => <Badge>{row.original.role}</Badge> },
        { id: "projects", header: "Projects", cell: ({ row }) => row.original.role === "admin" ? "All" : row.original.project_ids.length },
        { id: "expires", header: "Expires", cell: ({ row }) => dateLabel(row.original.expires_at) },
        { id: "actions", header: "Actions", cell: ({ row }) => <div className="button-row">
          <Button variant="secondary" size="small" onClick={() => { setReplacing(true); setDraft(row.original); }}>Replace link</Button>
          <Button variant="ghost" size="small" onClick={() => { revoke.reset(); setRevoking(row.original); }}>Revoke</Button>
        </div> },
      ]}/>}
    </Card>}
    {canManage && draft && <InviteDialog path={path} draft={draft} replacing={replacing} projects={projects} onClose={() => setDraft(undefined)}/>}
    {canManage && assigned && <Dialog title={"Projects for " + assigned.name} onClose={() => setAssigned(undefined)}>
      <form className="form" onSubmit={event => { event.preventDefault(); grant.mutate({ member: assigned, ids: new FormData(event.currentTarget).getAll("projects").map(String) }); }}>
        <ProjectOptions projects={projects} selected={assigned.projects}/>
        <ErrorMessage error={grant.error}/><Button disabled={grant.isPending}>Save project access</Button>
      </form>
    </Dialog>}
    {canManage && removing && <Dialog title="Remove member" onClose={() => setRemoving(undefined)}><p>Remove {removing.name} from {org.name}?</p>
      <ErrorMessage error={remove.error}/><Button variant="danger" onClick={() => remove.mutate(removing)} disabled={remove.isPending}>Remove member</Button>
    </Dialog>}
    {canManage && revoking && <Dialog title="Revoke invitation" onClose={() => setRevoking(undefined)}><p>The invitation for {revoking.email} will stop working.</p>
      <ErrorMessage error={revoke.error}/><Button variant="danger" onClick={() => revoke.mutate(revoking)} disabled={revoke.isPending}>Revoke invitation</Button>
    </Dialog>}
  </>;
}

function ProjectOptions({ projects, selected }: { projects: Project[]; selected: string[] }) {
  return <fieldset className="form"><legend>Project access</legend>
    {projects.length ? projects.map(project => <label className="check-label" key={project.id}>
      <input className="checkbox checkbox-primary checkbox-sm" type="checkbox" name="projects" value={project.id} defaultChecked={selected.includes(project.id)}/>
      {project.name}
    </label>) : <p>There are no active projects in this workspace.</p>}
  </fieldset>;
}

function InviteDialog({ path, draft, replacing, projects, onClose }: {
  path: string; draft: InvitationDraft; replacing: boolean; projects: Project[]; onClose: () => void;
}) {
  const [role, setRole] = useState<Role>(draft.role);
  const [copyMessage, setCopyMessage] = useState("");
  const create = useAction((body: InvitationDraft) => api<InvitationLink>(path + "/invitations", "POST", body), "Invitation created.");
  const link = create.data;
  async function copyLink() {
    try {
      await navigator.clipboard.writeText(link!.accept_url);
      setCopyMessage("Invitation link copied.");
    } catch {
      setCopyMessage("Select the invitation link to copy it manually.");
    }
  }
  return <Dialog title={replacing ? "Replace invitation link" : "Invite a team member"} onClose={onClose}>
    {link ? <div className="form"><p>{link.smtp_configured ? "Email delivery was requested. You can also copy the link and share it directly." :
      "Email delivery is unavailable. Copy the link and share it directly with the invited person."}</p>
      <Field label="Invitation link"><input readOnly value={link.accept_url} onFocus={event => event.target.select()}/></Field>
      <div className="button-row"><Button onClick={copyLink}><Copy size={16}/> Copy invitation link</Button><Button variant="secondary" onClick={onClose}>Done</Button></div>
      <p role="status">{copyMessage}</p>
    </div> : <form className="form" onSubmit={event => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      create.mutate({ email: String(form.get("email")), role, project_ids: role === "admin" ? [] : form.getAll("projects").map(String) });
    }}>
      {replacing && <p>The previous link will stop working when you create a replacement.</p>}
      <Field label="Email address"><input required type="email" name="email" defaultValue={draft.email} readOnly={replacing}/></Field>
      <Field label="Role"><select value={role} onChange={event => setRole(event.target.value as Role)}>{roleOptions}</select></Field>
      {role === "admin" ? <p>Admins can access every project and manage the team.</p> : <>
        <ProjectOptions projects={projects} selected={draft.project_ids}/>
        <p>Selected projects are available as soon as they join. You can also assign projects later.</p>
      </>}
      <ErrorMessage error={create.error}/><Button disabled={create.isPending}>{replacing ? "Create replacement link" : "Create invitation"}</Button>
    </form>}
  </Dialog>;
}
