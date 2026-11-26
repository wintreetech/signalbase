"use client";

import { useState } from "react";
import { Coins, ReceiptText, RefreshCw, ShieldCheck } from "lucide-react";
import { Badge, Card, DataTable, Dialog, Empty, ErrorMessage, Field, Heading, Loading } from "@/components/common";
import { Button } from "@/components/ui/button";
import { useData } from "@/hooks/use-data";
import { dateLabel, human } from "@/lib/utils";
import { api } from "@/services/api";
import { useAction } from "@/features/workspace/context";
import { currencies, formatMoney } from "./preferences";
import type { Invoice, Rate, Subscription, TopUpOffer, Wallet } from "./types";

const base = "/admin/billing";
const minor = (amount: FormDataEntryValue | null) => {
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(String(amount ?? ""));
  if (!match) throw new Error("Enter an amount with up to two decimal places.");
  return Number(match[1]) * 100 + Number((match[2] || "").padEnd(2, "0"));
};
type AdminInvoice = Invoice & { workspace: string };
type AdminSubscription = Subscription & { workspace: string };
type Checkout = { id: string; invoice: string; status: string; can_verify: boolean; created_at: string };
type Policy = { environment_enabled: boolean; armed: boolean; configured: boolean; available: boolean; currencies: string[] };

function Invoices() {
  const rows = useData<AdminInvoice[]>(base + "/invoices");
  const [target, setTarget] = useState<AdminInvoice>();
  const confirm = useAction((form: FormData) => api(base + "/invoices/" + target!.id + "/confirm", "POST", {
    currency: target!.currency, amount_minor: target!.currency === "JPY" ? Number(form.get("received")) : minor(form.get("received")),
    reference: form.get("reference"), received_on: form.get("received_on"), confirmed: form.has("confirmed"),
  }), "Payment confirmed and invoice updated.", () => setTarget(undefined));
  return <><Heading title="Invoices" text="Review open invoices and confirm payments received outside the application."/>
    <Card><ErrorMessage error={rows.error}/>{rows.isPending ? <Loading/> : <DataTable rows={rows.data || []} empty="No issued invoices" columns={[
      { accessorKey: "workspace", header: "Workspace" }, { accessorKey: "number", header: "Invoice" },
      { accessorKey: "amount_minor", header: "Amount", cell: ({ row }) => formatMoney(row.original.amount_minor, row.original.currency) + " " + row.original.currency },
      { accessorKey: "credit_amount", header: "Wallet credits", cell: ({ row }) => row.original.credit_amount?.toLocaleString() ?? "—" },
      { accessorKey: "status", header: "Status", cell: ({ row }) => <Badge tone={row.original.status === "paid" ? "green" : "neutral"}>{human(row.original.status)}</Badge> },
      { accessorKey: "created_at", header: "Issued", cell: ({ row }) => dateLabel(row.original.created_at) },
      { id: "confirm", header: "Actions", cell: ({ row }) => row.original.status === "open" ?
        <Button size="small" variant="secondary" onClick={() => { confirm.reset(); setTarget(row.original); }}>Confirm payment</Button> : null },
    ]}/>}</Card>
    {target && <Dialog title={"Confirm payment for " + target.number} onClose={() => setTarget(undefined)}><form className="form" onSubmit={event => { event.preventDefault(); confirm.mutate(new FormData(event.currentTarget)); }}>
      <p>Invoice total {formatMoney(target.amount_minor, target.currency)} {target.currency}{target.credit_amount != null && " · " + target.credit_amount.toLocaleString() + " wallet credits"}</p>
      <Field label={"Confirmed amount (" + target.currency + ")"}><input name="received" type="number" min={0} step={target.currency === "JPY" ? "1" : "0.01"} required/></Field>
      <Field label="Payment reference"><input name="reference" minLength={5} maxLength={100} required/></Field>
      <Field label="Date received"><input name="received_on" type="date" required/></Field>
      <label className="check-label"><input className="checkbox checkbox-primary checkbox-sm" type="checkbox" name="confirmed" required/> I verified this payment in our settlement records.</label>
      <ErrorMessage error={confirm.error}/><Button disabled={confirm.isPending}>Record confirmed payment</Button>
    </form></Dialog>}
  </>;
}

function Subscriptions() {
  const rows = useData<AdminSubscription[]>(base + "/subscriptions");
  const [target, setTarget] = useState<{ row: AdminSubscription; action: string }>();
  const update = useAction((value: NonNullable<typeof target>) => api(base + "/subscriptions/" + value.row.id + "/policy", "POST", { action: value.action }), "Subscription updated.", () => setTarget(undefined));
  return <><Heading title="Subscriptions" text="Review active terms, pending requests, and renewal dates."/><Card><ErrorMessage error={rows.error}/>{rows.isPending ? <Loading/> : <DataTable rows={rows.data || []} columns={[
    { accessorKey: "workspace", header: "Workspace" }, { accessorKey: "plan", header: "Plan" }, { accessorKey: "version", header: "Version" },
    { accessorKey: "status", header: "Status", cell: ({ row }) => <Badge>{human(row.original.status)}</Badge> },
    { accessorKey: "ends_at", header: "Term end", cell: ({ row }) => dateLabel(row.original.ends_at) },
    { id: "action", header: "Actions", cell: ({ row }) => <div className="button-row">{(["active", "scheduled", "suspended"].includes(row.original.status) || row.original.status === "pending_activation") &&
      <>{row.original.status !== "pending_activation" && <Button variant="secondary" size="small" onClick={() => setTarget({ row: row.original, action: row.original.status === "suspended" ? "resume" : "suspend" })}>{row.original.status === "suspended" ? "Resume" : "Suspend"}</Button>}
        {row.original.status !== "suspended" && <Button variant="ghost" size="small" onClick={() => setTarget({ row: row.original, action: "cancel" })}>Cancel</Button>}</>}</div> },
  ]}/>}</Card>
  {target && <Dialog title="Confirm subscription change" onClose={() => setTarget(undefined)}><p>{target.row.workspace} · {target.row.plan} · {human(target.action)}</p>
    <ErrorMessage error={update.error}/><Button disabled={update.isPending} onClick={() => update.mutate(target)}>Confirm change</Button></Dialog>}</>;
}

function Payments() {
  const config = useData<Policy>(base + "/payment-policy");
  const rows = useData<Checkout[]>(base + "/checkouts");
  const [confirmEnable, setConfirmEnable] = useState(false);
  const update = useAction((armed: boolean) => api(base + "/payment-policy", "PUT", { armed }), "Payment policy updated.", () => setConfirmEnable(false));
  const verify = useAction((id: string) => api(base + "/checkouts/" + id + "/verify", "POST"), "Payment status checked.");
  const data = config.data;
  return <><Heading title="Payments" text="Control hosted checkout and verify individual payment attempts."/>
    <Card title="Automatic checkout" icon={ShieldCheck}><ErrorMessage error={config.error || update.error}/>
      {config.isPending ? <Loading/> : data && <><div><Badge tone={data.available ? "green" : "neutral"}>{data.available ? "Enabled" : "Off"}</Badge></div>
        <p>{!data.environment_enabled ? "The backend payment switch is off." : !data.configured ? "Merchant configuration is incomplete." : data.armed ? "The administrator switch is on." : "The administrator switch is off."}</p>
        {data.armed ? <Button variant="secondary" onClick={() => update.mutate(false)} disabled={update.isPending}>Turn off automatic payments</Button> :
          <Button disabled={!data.environment_enabled || !data.configured || update.isPending} onClick={() => setConfirmEnable(true)}>Arm automatic payments</Button>}</>}
    </Card>
    <Card title="Checkout attempts"><ErrorMessage error={rows.error || verify.error}/>{rows.isPending ? <Loading/> : <DataTable rows={rows.data || []} empty="No checkout attempts" columns={[
      { accessorKey: "invoice", header: "Invoice" }, { accessorKey: "status", header: "Status" },
      { accessorKey: "created_at", header: "Opened", cell: ({ row }) => dateLabel(row.original.created_at) },
      { id: "action", header: "Actions", cell: ({ row }) => row.original.can_verify && data?.available
        ? <Button variant="secondary" size="small" disabled={verify.isPending} onClick={() => verify.mutate(row.original.id)}>Verify status</Button> : null },
    ]}/>}</Card>
    {confirmEnable && <Dialog title="Enable automatic payments" onClose={() => setConfirmEnable(false)}>
      <p>Workspace administrators will be able to open hosted checkout for eligible invoices.</p><ErrorMessage error={update.error}/>
      <Button onClick={() => update.mutate(true)} disabled={update.isPending}>Confirm enablement</Button></Dialog>}
  </>;
}

type ManagedWorkspace = { id: string; name: string; admin_email: string | null; suspended: boolean };
type ManagedWallet = { wallet: Wallet; activity: { id: string; description: string; amount: number; created_at: string }[] };
type Adjustment = { org_id: string; amount: number; days: number | null; reference: string };

function Credits() {
  const [search, setSearch] = useState("");
  const [workspaceId, setWorkspaceId] = useState("");
  const [direction, setDirection] = useState("add");
  const [adjustment, setAdjustment] = useState<Adjustment>();
  const orgs = useData<ManagedWorkspace[]>(base + "/workspace-list?q=" + encodeURIComponent(search));
  const selected = orgs.data?.find(item => item.id === workspaceId);
  const managed = useData<ManagedWallet>(workspaceId ? base + "/workspaces/" + workspaceId + "/wallet" : null);
  const pricing = useData<{ top_up: TopUpOffer }>("/pricing");
  const config = useData<{ values: Record<string, number> }>(base + "/credits/config");
  const topup = useAction((value: Adjustment) => api(base + "/credits", "POST", value), "Wallet adjustment recorded.", () => setAdjustment(undefined));
  const rate = useAction((value: number) => api(base + "/wallet-rate", "PUT", { credits_per_usd: value }), "Wallet rate saved.");
  const rules = useAction((value: string) => api(base + "/credits/config", "PUT", { values: JSON.parse(value) }), "Credit weights saved.");
  return <><Heading title="Credits" text="Manage any workspace wallet, the top-up rate, and credit costs for new runs."/>
    <div className="dashboard-grid equal"><Card title="Find a workspace" icon={Coins}><ErrorMessage error={orgs.error || managed.error}/>
      <form className="form" onSubmit={event => { event.preventDefault(); setWorkspaceId(""); setSearch(String(new FormData(event.currentTarget).get("search")).trim()); }}>
        <Field label="Workspace name, ID, or member email"><input className="input" name="search" type="search" maxLength={160}/></Field>
        <Button variant="secondary">Search workspaces</Button>
      </form>
      <Field label="Workspace"><select value={workspaceId} onChange={event => { setWorkspaceId(event.target.value); topup.reset(); }} disabled={orgs.isPending}>
        <option value="">Select workspace</option>{orgs.data?.map(item => <option value={item.id} key={item.id}>{item.name}{item.admin_email ? " · " + item.admin_email : ""}{item.suspended ? " (suspended)" : ""}</option>)}</select></Field>
      {orgs.data?.length === 0 && <p>No workspaces match this search.</p>}
      {managed.data && <div className="wallet-admin-stats">
        <p><strong>{managed.data.wallet.available.toLocaleString()}</strong> available</p><p><strong>{managed.data.wallet.reserved.toLocaleString()}</strong> reserved</p>
        <p><strong>{managed.data.wallet.period_used.toLocaleString()}</strong> used this month</p></div>}
    </Card>
    <Card title="Adjust wallet balance"><form key={workspaceId} className="form" onSubmit={event => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      topup.reset();
      setAdjustment({ org_id: workspaceId, amount: Number(form.get("amount")) * (direction === "add" ? 1 : -1),
        days: form.get("days") ? Number(form.get("days")) : null, reference: String(form.get("reference")).trim() });
    }}>
      <div className="form-grid"><Field label="Adjustment"><select value={direction} onChange={event => setDirection(event.target.value)}><option value="add">Add credits</option><option value="remove">Remove available credits</option></select></Field>
        <Field label="Credits"><input className="input" name="amount" type="number" min={1} max={500000} required/></Field></div>
      {direction === "add" && <Field label="Expires in days" help="Leave blank to add credits without an expiry."><input className="input" name="days" type="number" min={1} max={365}/></Field>}
      <Field label="Adjustment reference"><input className="input" name="reference" minLength={5} maxLength={80} required/></Field>
      <Button disabled={!selected || !managed.data || topup.isPending}>Review adjustment</Button></form></Card></div>
    {managed.data && <Card title="Recent wallet activity"><DataTable rows={managed.data.activity} empty="No wallet activity yet" columns={[
      { accessorKey: "description", header: "Activity" },
      { accessorKey: "amount", header: "Credits", cell: ({ row }) => row.original.amount.toLocaleString() },
      { accessorKey: "created_at", header: "Recorded", cell: ({ row }) => dateLabel(row.original.created_at) },
    ]}/></Card>}
    <div className="dashboard-grid equal"><Card title="Wallet purchase rate"><ErrorMessage error={pricing.error || rate.error}/>
      {pricing.isPending ? <Loading/> : pricing.data && <form key={pricing.data.top_up.credits_per_usd} className="form" onSubmit={event => {
        event.preventDefault(); rate.mutate(Number(new FormData(event.currentTarget).get("rate")));
      }}><Field label="Credits per US dollar" help="Applies to new invoices. Issued invoices keep their quoted credits."><input className="input" name="rate" type="number" min={1} max={1000} defaultValue={pricing.data.top_up.credits_per_usd} required/></Field>
        <Button disabled={rate.isPending}>Save wallet rate</Button></form>}</Card>
      <Card title="Credit weights"><ErrorMessage error={config.error || rules.error}/>{config.isPending ? <Loading/> : config.data && <form className="form" onSubmit={e => { e.preventDefault(); rules.mutate(String(new FormData(e.currentTarget).get("weights"))); }}>
        <Field label="Weights by platform and collection method"><textarea name="weights" rows={11} defaultValue={JSON.stringify(config.data.values, null, 2)}/></Field><Button disabled={rules.isPending}>Save credit weights</Button></form>}</Card></div>
    {adjustment && <Dialog title="Confirm wallet adjustment" onClose={() => setAdjustment(undefined)}>
      <p>{adjustment.amount > 0 ? "Add" : "Remove"} {Math.abs(adjustment.amount).toLocaleString()} credits for <strong>{selected?.name}</strong>.</p>
      <ErrorMessage error={topup.error}/><Button variant={adjustment.amount < 0 ? "danger" : "primary"} disabled={topup.isPending}
        onClick={() => topup.mutate(adjustment)}>Confirm adjustment</Button></Dialog>}
  </>;
}

function Rates() {
  const data = useData<{ provider: string; rates: Record<string, Rate | null> }>(base + "/exchange-rates");
  const refresh = useAction(() => api(base + "/exchange-rates/refresh", "POST"), "Exchange-rate refresh complete.");
  const change = useAction((form: FormData) => api(base + "/exchange-rates/" + form.get("currency"), "PUT", { rate: form.get("rate") || null }), "Exchange-rate policy updated.");
  const rows = Object.entries(data.data?.rates || {}).map(([code, rate]) => ({ code, rate }));
  return <><Heading title="Currency & exchange rates" text="Review cached USD rates and set operator overrides." action={<Button variant="secondary" disabled={refresh.isPending || data.data?.provider !== "frankfurter"} onClick={() => refresh.mutate()}><RefreshCw size={16}/> Refresh rates</Button>}/>
    <ErrorMessage error={data.error || refresh.error || change.error}/>
    <Card title="USD base rates"><DataTable rows={rows} columns={[
      { accessorKey: "code", header: "Currency", cell: ({ row }) => row.original.code + " · " + currencies[row.original.code] },
      { id: "rate", header: "Rate", cell: ({ row }) => row.original.rate?.rate || "Unavailable" },
      { id: "source", header: "Source", cell: ({ row }) => row.original.rate?.source || "—" },
      { id: "date", header: "Observed", cell: ({ row }) => dateLabel(row.original.rate?.observed_at) + (row.original.rate?.stale ? " · Cached" : "") },
    ]}/></Card><Card title="Manual rate override"><form className="form" onSubmit={e => { e.preventDefault(); change.mutate(new FormData(e.currentTarget)); }}>
      <Field label="Currency"><select name="currency">{Object.entries(currencies).filter(([code]) => code !== "USD").map(([code, name]) => <option key={code} value={code}>{code} · {name}</option>)}</select></Field>
      <Field label="Currency units per USD" help="Leave empty to remove the override."><input name="rate" type="number" min="0.00000001" step="any"/></Field><Button disabled={change.isPending}>Save override</Button></form></Card>
  </>;
}

type Financials = { credits_purchased: number; invoiced_usd_minor: number; collected_usd_minor: number; supplier_actual_micro: number; supplier_estimated_micro: number; contribution_after_known_costs_usd_minor: number; open_invoices: number; credits_used: number; settlements: { id: string; invoice_id: string; method: string; reference: string; currency: string; amount_minor: number; recorded_at: string }[] };
function FinancialOverview() {
  const data = useData<Financials>(base + "/financials");
  const info = data.data;
  const metrics: [string, string][] = info ? [
    ["Invoiced this month", formatMoney(info.invoiced_usd_minor)], ["Collected this month", formatMoney(info.collected_usd_minor)],
    ["Known supplier costs this month", "$" + (info.supplier_actual_micro / 1_000_000).toFixed(6)], ["Estimated unreconciled supplier costs", "$" + (info.supplier_estimated_micro / 1_000_000).toFixed(6)],
    ["Receipts less known supplier costs", formatMoney(info.contribution_after_known_costs_usd_minor)], ["Credits used this month", info.credits_used.toLocaleString()],
    ["Credits purchased this month", info.credits_purchased.toLocaleString()], ["Open invoices", info.open_invoices.toLocaleString()],
  ] : [];
  return <><Heading title="Financial overview" text="Review invoicing, confirmed wallet purchases, and supplier spending."/><ErrorMessage error={data.error}/>
    {data.isPending ? <Loading/> : info && <><div className="balance-grid">{metrics.map(([label, value]) => <Card title={label} key={label}><strong className="balance-number">{value}</strong></Card>)}</div>
      <Card title="Recorded settlements" icon={ReceiptText}><DataTable rows={info.settlements} empty="No payments recorded for this month" columns={[
        { accessorKey: "reference", header: "Reference" }, { accessorKey: "method", header: "Method" },
        { accessorKey: "amount_minor", header: "Amount", cell: ({ row }) => formatMoney(row.original.amount_minor, row.original.currency) + " " + row.original.currency },
        { accessorKey: "recorded_at", header: "Recorded", cell: ({ row }) => dateLabel(row.original.recorded_at) },
      ]}/></Card></>}
  </>;
}

export const commerceSections = { finance: FinancialOverview, subscriptions: Subscriptions, payments: Payments, invoices: Invoices, credits: Credits, currencies: Rates };
