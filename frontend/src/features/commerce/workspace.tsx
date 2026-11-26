"use client";

import Link from "next/link";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Coins, Download, FileText, Layers, ReceiptText } from "lucide-react";
import { Badge, Card, DataTable, Dialog, Empty, ErrorMessage, Heading, Loading } from "@/components/common";
import { Button } from "@/components/ui/button";
import { useData } from "@/hooks/use-data";
import { dateLabel, human, platformNames } from "@/lib/utils";
import { api, download } from "@/services/api";
import { useAction, useWorkspace } from "@/features/workspace/context";
import { TopUpSelector } from "./pricing";
import { formatMoney } from "./preferences";
import type { Billing, Invoice, Wallet } from "./types";

export const billingPath = (id: string) => "/billing/workspaces/" + id;
type CreditEntry = { id: string; kind: string; amount: number; description: string; platform: string | null; project_id: string | null; created_at: string };
type Purchase = { amount_usd: number; expected_credits: number; request_id: string };

function WalletStats({ wallet }: { wallet: Wallet }) {
  return <div className="balance-grid">
    <Card title="Available credits" icon={Coins}><strong className="balance-number">{wallet.available.toLocaleString()}</strong><span>Ready for your next run</span></Card>
    <Card title="Reserved credits" icon={Layers}><strong className="balance-number">{wallet.reserved.toLocaleString()}</strong><span>Held for approved requests</span></Card>
    <Card title="Credits used this month" icon={ReceiptText}><strong className="balance-number">{wallet.period_used.toLocaleString()}</strong>
      <span>Credits spent on confirmed usage</span></Card>
  </div>;
}

function CreditHistory({ path }: { path: string }) {
  const { projects } = useWorkspace();
  const [offset, setOffset] = useState(0);
  const ledger = useData<{ items: CreditEntry[]; next_offset: number | null }>(path + "/credits?offset=" + offset);
  return <Card title="Credit activity"><ErrorMessage error={ledger.error}/>{ledger.isPending ? <Loading/> : <DataTable rows={ledger.data?.items || []} columns={[
    { accessorKey: "description", header: "Activity" },
    { accessorKey: "kind", header: "Type", cell: ({ row }) => <Badge>{human(row.original.kind)}</Badge> },
    { accessorKey: "amount", header: "Credits", cell: ({ row }) => row.original.amount.toLocaleString() },
    { accessorKey: "project_id", header: "Project", cell: ({ row }) => projects.find(project => project.id === row.original.project_id)?.name || "—" },
    { accessorKey: "platform", header: "Platform", cell: ({ row }) => platformNames[row.original.platform || ""] || "—" },
    { accessorKey: "created_at", header: "Recorded", cell: ({ row }) => dateLabel(row.original.created_at) },
  ]} empty="No credit activity yet"/>}
    <div className="button-row">{offset > 0 && <Button variant="secondary" size="small" onClick={() => setOffset(Math.max(0, offset - 50))}>Previous</Button>}
      {ledger.data?.next_offset != null && <Button variant="secondary" size="small" onClick={() => setOffset(ledger.data!.next_offset!)}>Next</Button>}</div>
  </Card>;
}

function redirectToCheckout(data: { forward_url: string; fields: Record<string, string> }) {
  const destination = new URL(data.forward_url);
  if (destination.protocol !== "https:") throw new Error("The payment link is unavailable.");
  const form = document.createElement("form");
  form.action = destination.href;
  form.method = "post";
  for (const [name, value] of Object.entries(data.fields)) {
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = name;
    input.value = value;
    form.appendChild(input);
  }
  document.body.appendChild(form);
  form.submit();
}

function WalletPurchases({ path, billing, initialAmount }: { path: string; billing: Billing; initialAmount?: number }) {
  const [purchase, setPurchase] = useState<Purchase | null>(null);
  const [cancel, setCancel] = useState<Invoice | null>(null);
  const client = useQueryClient();
  const create = useAction((quote: Purchase) => api<Invoice>(path + "/top-ups", "POST", quote), "Wallet invoice created.", () => setPurchase(null));
  const withdraw = useAction((invoice: Invoice) => api(path + "/top-ups/" + invoice.id + "/withdraw", "POST"), "Wallet invoice withdrawn.", () => setCancel(null));
  const invoiceDownload = useAction((invoice: Invoice) => download(path + "/invoices/" + invoice.id + "/pdf", invoice.number + ".pdf"));
  const automatic = useAction(async (invoice: Invoice) => redirectToCheckout(await api(path + "/invoices/" + invoice.id + "/checkout", "POST")));
  const pending = billing.invoices.find(invoice => invoice.status === "open" && invoice.credit_amount != null);
  const openReview = (amount: number, credits: number) => {
    create.reset();
    setPurchase({ amount_usd: amount, expected_credits: credits, request_id: crypto.randomUUID() });
  };
  return <>
    {pending ? <Card className="wallet-pending" title="Top-up awaiting payment confirmation" icon={ReceiptText}>
      <p><strong>{pending.number}</strong> · {formatMoney(pending.amount_minor, pending.currency)} {pending.currency} · {pending.credit_amount?.toLocaleString()} credits</p>
      <p>{billing.checkout_available && billing.checkout_currencies.includes(pending.currency)
        ? "Pay the invoice using an available settlement method. The wallet updates after payment is verified."
        : "Contact billing with your invoice number for payment instructions. Your credits appear after an administrator confirms payment."}</p>
      <div className="button-row"><Button asChild variant="secondary"><Link href="/contact">Contact billing</Link></Button>
        <Button variant="ghost" onClick={() => { withdraw.reset(); setCancel(pending); }}>Withdraw request</Button></div>
    </Card> : <TopUpSelector key={initialAmount} offer={billing.top_up} initialAmount={initialAmount} onReview={openReview}
      disabled={!billing.settlement_currencies.includes("USD")}/>}
    {!billing.settlement_currencies.includes("USD") && <p className="notice">USD wallet funding is unavailable. Contact billing for help.</p>}
    <ErrorMessage error={invoiceDownload.error || automatic.error}/>
    <Card title="Invoices" icon={FileText}><DataTable rows={billing.invoices} empty="No invoices yet" columns={[
      { accessorKey: "number", header: "Invoice" },
      { accessorKey: "description", header: "Description" },
      { accessorKey: "amount_minor", header: "Amount", cell: ({ row }) => formatMoney(row.original.amount_minor, row.original.currency) + " " + row.original.currency },
      { accessorKey: "status", header: "Status", cell: ({ row }) => <Badge tone={row.original.status === "paid" ? "green" : row.original.status === "open" ? "amber" : "neutral"}>{human(row.original.status)}</Badge> },
      { accessorKey: "created_at", header: "Issued", cell: ({ row }) => dateLabel(row.original.created_at) },
      { id: "actions", header: "Actions", cell: ({ row }) => <div className="button-row table-actions">
        <Button size="small" variant="secondary" onClick={() => invoiceDownload.mutate(row.original)}><Download size={15}/> PDF</Button>
        {row.original.status === "open" && billing.checkout_available && billing.checkout_currencies.includes(row.original.currency) &&
          <Button size="small" disabled={automatic.isPending} onClick={() => automatic.mutate(row.original)}>Pay invoice</Button>}</div> },
    ]}/></Card>
    <CreditHistory path={path}/>
    {purchase && <Dialog title="Review wallet top-up" onClose={() => setPurchase(null)}>
      <p>{formatMoney(purchase.amount_usd * 100)} USD adds <strong>{purchase.expected_credits.toLocaleString()} credits</strong> after payment confirmation.</p>
      <ErrorMessage error={create.error}/>
      <Button disabled={create.isPending} onClick={() => create.mutate(purchase, { onError: () => client.invalidateQueries({ queryKey: [path] }) })}>Create invoice</Button>
    </Dialog>}
    {cancel && <Dialog title="Withdraw wallet invoice" onClose={() => setCancel(null)}>
      <p>Withdraw {cancel.number} only if you haven’t sent payment. Contact billing if you have already paid.</p><ErrorMessage error={withdraw.error}/>
      <Button variant="danger" disabled={withdraw.isPending} onClick={() => withdraw.mutate(cancel)}>Withdraw invoice</Button>
    </Dialog>}
  </>;
}

export function CreditWallet({ initialAmount }: { initialAmount?: number }) {
  const { organization } = useWorkspace();
  const path = organization ? billingPath(organization.id) : null;
  const billing = useData<Billing>(path, 15000);
  return <><Heading title="Credit wallet" text="Top up your workspace and track what each approved run uses."/>
    {!organization || !path ? <Card><Empty title="Set up your workspace" description="Create a workspace to receive credits and run your first analysis."
      action={<Button asChild><Link href={"/dashboard/onboarding" + (initialAmount ? "?fund=" + initialAmount : "")}>Start setup</Link></Button>}/></Card> :
      billing.isPending ? <Loading/> : <><ErrorMessage error={billing.error}/>
        {billing.data && <><WalletStats wallet={billing.data.wallet}/>
          {organization.role === "admin" ? <WalletPurchases key={organization.id} path={path} billing={billing.data} initialAmount={initialAmount}/>
            : <p className="notice">A workspace administrator can add credits and manage invoices.</p>}</>}
      </>}
  </>;
}
