"use client";

import type { ButtonHTMLAttributes, ReactNode } from "react";

export function Card({ title, children, className = "", actions }: {
  title?: ReactNode; children: ReactNode; className?: string; actions?: ReactNode;
}) {
  return (
    <section className={`rounded-xl border border-zinc-800 bg-zinc-900/60 p-5 ${className}`}>
      {(!!title || !!actions) && (
        <div className="mb-4 flex items-center justify-between gap-3">
          {!!title && <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-400">{title}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

export function Field({ label, hint, children }: { label: ReactNode; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-sm font-medium text-zinc-300">{label}</span>
      {children}
      {!!hint && <span className="block text-xs text-zinc-500">{hint}</span>}
    </label>
  );
}

const inputCls =
  "w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 outline-none focus:border-violet-500 disabled:opacity-50";

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`${inputCls} ${props.className || ""}`} />;
}

export function Textarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={`${inputCls} ${props.className || ""}`} />;
}

export function Select({ value, onChange, options, disabled }: {
  value: string; onChange: (v: string) => void; disabled?: boolean;
  options: { value: string; label: string; disabled?: boolean }[];
}) {
  return (
    <select value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)} className={inputCls}>
      {options.map((o) => (
        <option key={o.value} value={o.value} disabled={o.disabled}>{o.label}</option>
      ))}
    </select>
  );
}

export function Checkbox({ checked, onChange, label, hint, disabled }: {
  checked: boolean; onChange: (v: boolean) => void; label: ReactNode; hint?: ReactNode; disabled?: boolean;
}) {
  return (
    <label className={`flex items-start gap-3 ${disabled ? "opacity-50" : "cursor-pointer"}`}>
      <input type="checkbox" className="mt-1 h-4 w-4 accent-violet-500" checked={checked} disabled={disabled}
        onChange={(e) => onChange(e.target.checked)} />
      <span>
        <span className="text-sm text-zinc-200">{label}</span>
        {!!hint && <span className="block text-xs text-zinc-500">{hint}</span>}
      </span>
    </label>
  );
}

type Variant = "primary" | "secondary" | "danger" | "ghost";
const variants: Record<Variant, string> = {
  primary: "bg-violet-600 hover:bg-violet-500 text-white",
  secondary: "bg-zinc-800 hover:bg-zinc-700 text-zinc-100 border border-zinc-700",
  danger: "bg-red-700/80 hover:bg-red-600 text-white",
  ghost: "hover:bg-zinc-800 text-zinc-300",
};

export function Button({ variant = "primary", className = "", ...props }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button {...props}
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${variants[variant]} ${className}`} />
  );
}

export function Tabs<T extends string>({ value, onChange, tabs }: {
  value: T; onChange: (v: T) => void; tabs: { value: T; label: ReactNode }[];
}) {
  return (
    <div className="inline-flex rounded-lg border border-zinc-700 bg-zinc-950 p-1">
      {tabs.map((t) => (
        <button key={t.value} type="button" onClick={() => onChange(t.value)}
          className={`rounded-md px-3 py-1.5 text-sm ${value === t.value ? "bg-violet-600 text-white" : "text-zinc-400 hover:text-zinc-200"}`}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Alert({ kind = "error", children }: { kind?: "error" | "warn" | "info" | "ok"; children: ReactNode }) {
  const cls = {
    error: "border-red-800 bg-red-950/50 text-red-200",
    warn: "border-amber-800 bg-amber-950/40 text-amber-200",
    info: "border-sky-800 bg-sky-950/40 text-sky-200",
    ok: "border-emerald-800 bg-emerald-950/40 text-emerald-200",
  }[kind];
  return <div className={`rounded-lg border px-4 py-3 text-sm ${cls}`}>{children}</div>;
}

export function Badge({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <span className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ${className}`}>{children}</span>;
}

export function Bar({ value, className = "" }: { value: number; className?: string }) {
  const v = Math.max(0, Math.min(100, value || 0));
  return (
    <div className={`h-2 w-full overflow-hidden rounded-full bg-zinc-800 ${className}`}>
      <div className="h-full rounded-full bg-gradient-to-r from-violet-600 to-fuchsia-500 transition-all" style={{ width: `${v}%` }} />
    </div>
  );
}

export function PageHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div className="mb-6">
      <h1 className="text-2xl font-bold text-zinc-100">{title}</h1>
      {!!subtitle && <p className="mt-1 text-sm text-zinc-400">{subtitle}</p>}
    </div>
  );
}
