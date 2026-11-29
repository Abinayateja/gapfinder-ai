import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { ErrorBox, Spinner, StatusChip } from "../components/ui.jsx";

const fmt = (m) => (m >= 60 ? `${Math.floor(m / 60)}h${m % 60 ? ` ${m % 60}m` : ""}` : `${m}m`);

export default function RevisionPlan() {
  const [plan, setPlan] = useState(null);
  const [days, setDays] = useState(5);
  const [hours, setHours] = useState(2);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/plan").then((r) => {
      if (r.plan) { setPlan(r.plan); setDays(r.plan.days_requested); setHours(r.plan.hours_per_day); }
    }).catch((e) => setError(e.message)).finally(() => setBusy(false));
  }, []);

  async function generate(e) {
    e?.preventDefault();
    setBusy(true); setError("");
    try { setPlan(await api("/plan", { method: "POST", body: { days: Number(days), hours_per_day: Number(hours) } })); }
    catch (err) { setError(err.message); }
    setBusy(false);
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="h1">Revision plan</h1>
        <p className="mt-1 text-sm text-slate-500">Topics are ordered by <b>priority = (1 − accuracy) × (1 + 0.2 × past-paper questions)</b>. The plan updates itself every time you submit a quiz.</p>
      </div>

      <form onSubmit={generate} className="card flex flex-wrap items-end gap-4">
        <div>
          <label className="mb-1 block text-sm font-medium">Days left</label>
          <input type="number" min="1" max="60" className="input w-28" value={days} onChange={(e) => setDays(e.target.value)} />
        </div>
        <div>
          <label className="mb-1 block text-sm font-medium">Hours per day</label>
          <input type="number" min="0.5" max="16" step="0.5" className="input w-28" value={hours} onChange={(e) => setHours(e.target.value)} />
        </div>
        <button className="btn" disabled={busy}>{plan ? "Regenerate plan" : "Create plan"}</button>
      </form>

      {busy && <Spinner label="Building your plan…" />}
      <ErrorBox error={error} />

      {plan && !busy && (
        <>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
            <span>Plan version {plan.version} · based on {plan.based_on_attempt} quiz attempt(s)</span>
            <span>Time budget: {fmt(plan.total_minutes)}</span>
          </div>

          {plan.message && (
            <div className="card text-sm text-slate-600">{plan.message} <Link className="text-indigo-600 underline" to="/quiz">Take a quiz</Link></div>
          )}

          {(plan.changes?.removed_as_mastered?.length > 0 || plan.changes?.newly_added?.length > 0) && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
              <b>What changed since the last plan:</b>
              {plan.changes.removed_as_mastered.length > 0 && <div>Removed (now Strong): {plan.changes.removed_as_mastered.join(", ")}</div>}
              {plan.changes.newly_added.length > 0 && <div>Added: {plan.changes.newly_added.join(", ")}</div>}
            </div>
          )}

          <div className="grid gap-4 md:grid-cols-2">
            {plan.days.map((d) => (
              <div key={d.day} className="card">
                <div className="mb-3 flex items-center justify-between">
                  <h3 className="font-semibold">Day {d.day}</h3>
                  <span className="text-xs text-slate-500">{fmt(d.minutes)}</span>
                </div>
                <div className="space-y-3">
                  {d.slots.map((s, i) => (
                    <div key={i} className={`rounded-lg border px-3 py-2.5 ${s.type === "review" ? "border-dashed border-slate-300 bg-slate-50" : "border-slate-200"}`}>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold">{s.topic}{s.part > 1 ? ` (part ${s.part})` : ""}</span>
                        {s.status && <StatusChip status={s.status} />}
                        <span className="ml-auto text-xs font-medium text-indigo-600">{fmt(s.minutes)}</span>
                      </div>
                      <p className="mt-1 text-sm text-slate-600">{s.focus}</p>
                      {s.read?.length > 0 && <p className="mt-1 text-xs text-slate-400">📄 Read: {s.read.join(" · ")}</p>}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>

          {plan.mastered.length > 0 && <p className="text-sm text-slate-500">🟢 Skipped, already Strong: {plan.mastered.join(", ")}</p>}
          {plan.not_diagnosed.length > 0 && <p className="text-sm text-slate-500">⚪ Not diagnosed yet, take a quiz to include them: {plan.not_diagnosed.join(", ")}</p>}
          {plan.dropped_for_time.length > 0 && <p className="text-sm text-amber-700">⚠ Not enough time for: {plan.dropped_for_time.join(", ")}. Add more days or hours.</p>}
        </>
      )}
    </div>
  );
}
