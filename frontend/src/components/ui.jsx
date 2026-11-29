import React from "react";

export const STATUS = {
  Weak: { dot: "bg-red-500", chip: "bg-red-50 text-red-700 ring-red-200", bar: "bg-red-500", emoji: "🔴" },
  Medium: { dot: "bg-amber-400", chip: "bg-amber-50 text-amber-700 ring-amber-200", bar: "bg-amber-400", emoji: "🟡" },
  Strong: { dot: "bg-emerald-500", chip: "bg-emerald-50 text-emerald-700 ring-emerald-200", bar: "bg-emerald-500", emoji: "🟢" },
  Untested: { dot: "bg-slate-400", chip: "bg-slate-100 text-slate-600 ring-slate-200", bar: "bg-slate-300", emoji: "⚪" },
};

export function StatusChip({ status, children }) {
  const s = STATUS[status] || STATUS.Untested;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${s.chip}`}>
      <span className={`h-2 w-2 rounded-full ${s.dot}`} />
      {children || status}
    </span>
  );
}

export function SourceBadge({ citation, section }) {
  if (!citation) return null;
  return (
    <span className="inline-flex max-w-full items-center gap-1 rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700 ring-1 ring-inset ring-indigo-200">
      <span aria-hidden>📄</span>
      <span className="truncate">{citation}{section ? ` · ${section}` : ""}</span>
    </span>
  );
}

export function ErrorBox({ error }) {
  if (!error) return null;
  return <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>;
}

export function Spinner({ label = "Working…" }) {
  return (
    <div className="flex items-center gap-3 text-sm text-slate-500">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-indigo-200 border-t-indigo-600" />
      {label}
    </div>
  );
}

export function Empty({ title, children }) {
  return (
    <div className="card border-dashed text-center">
      <p className="font-semibold text-slate-700">{title}</p>
      <div className="mt-1 text-sm text-slate-500">{children}</div>
    </div>
  );
}

export function Bar({ pct, status }) {
  const s = STATUS[status] || STATUS.Untested;
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
      <div className={`h-full rounded-full ${s.bar}`} style={{ width: `${Math.max(0, Math.min(100, pct || 0))}%` }} />
    </div>
  );
}
