"use client";

import Link from "next/link";
import { cloneElement, isValidElement, useEffect, useId, useRef, type ReactElement } from "react";
import { Activity, CircleAlert, LoaderCircle, X } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { flexRender, getCoreRowModel, useReactTable, type ColumnDef } from "@tanstack/react-table";
import { Button } from "@/components/ui/button";

export function Logo({ href = "/" }: { href?: string }) {
  return <Link href={href} className="logo" aria-label="Signalbase home"><span className="logo-icon"><Activity size={21} strokeWidth={2.6}/></span>Signalbase<span className="logo-period">.</span></Link>;
}
export function Empty({ title, description, action }: { title: string; description?: string; action?: React.ReactNode }) {
  return <div className="empty"><span className="empty-icon"><Activity size={21}/></span><strong>{title}</strong>{description && <p>{description}</p>}{action}</div>;
}
export function Loading({ label = "Loading…" }: { label?: string }) {
  return <div className="loading" role="status"><LoaderCircle className="spinner" size={19}/>{label}</div>;
}
export function ErrorMessage({ error }: { error: unknown }) {
  return error ? <div className="error alert alert-error" role="alert"><CircleAlert size={17}/><span>{error instanceof Error ? error.message : String(error)}</span></div> : null;
}
export function Field({ label, children, help }: { label: string; children: React.ReactNode; help?: string }) {
  const generated = useId();
  if (!isValidElement(children)) return <div className="field"><span>{label}</span>{children}{help && <small>{help}</small>}</div>;
  const input = children as ReactElement<{ id?: string; type?: string; className?: string; "aria-describedby"?: string }>;
  const id = input.props.id || generated;
  const description = help ? generated + "-description" : input.props["aria-describedby"];
  const control = input.type === "select" ? "select" : input.type === "textarea" ? "textarea" :
    input.type === "input" && !["checkbox", "radio", "range", "hidden", "file"].includes(input.props.type || "") ? "input" : "";
  const className = [control, input.props.className].filter(Boolean).join(" ") || undefined;
  return <div className="field"><label htmlFor={id}>{label}</label>{cloneElement(input, { id, className, "aria-describedby": description })}
    {help && <small id={description}>{help}</small>}</div>;
}
export function Heading({ title, text, action }: { title: string; text: string; action?: React.ReactNode }) {
  return <div className="page-heading"><div><h1>{title}</h1><p>{text}</p></div>{action}</div>;
}
export function Card({ title, icon: Icon, children, action, className = "" }: { title?: string; icon?: LucideIcon; children: React.ReactNode; action?: React.ReactNode; className?: string }) {
  return <section className={"card " + className}>{title && <div className="card-heading"><h2>{Icon && <Icon size={17}/>} {title}</h2>{action}</div>}{children}</section>;
}
export function DataTable<T>({ rows, columns, empty = "No records in this view." }: { rows: T[]; columns: ColumnDef<T>[]; empty?: string }) {
  const table = useReactTable({ data: rows, columns, getCoreRowModel: getCoreRowModel() });
  if (!rows.length) return <Empty title={empty}/>;
  return <div className="table-scroll"><table className="table"><thead>{table.getHeaderGroups().map(group => <tr key={group.id}>{group.headers.map(header => <th key={header.id}>{flexRender(header.column.columnDef.header, header.getContext())}</th>)}</tr>)}</thead>
    <tbody>{table.getRowModel().rows.map(row => <tr key={row.id}>{row.getVisibleCells().map(cell => <td key={cell.id}>{flexRender(cell.column.columnDef.cell, cell.getContext())}</td>)}</tr>)}</tbody></table></div>;
}
export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { const dialog = ref.current; dialog?.showModal(); return () => dialog?.close(); }, []);
  return <dialog className="modal dialog-shell" ref={ref} onCancel={event => { event.preventDefault(); onClose(); }} aria-label={title}>
    <div className="modal-box dialog-panel">
      <div className="dialog-heading"><h2>{title}</h2><Button variant="ghost" size="icon" onClick={onClose} aria-label="Close dialog"><X size={19}/></Button></div>
      <div className="dialog-body">{children}</div>
    </div>
  </dialog>;
}
export function Badge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: string }) {
  return <span className={"badge badge-" + tone}>{children}</span>;
}
