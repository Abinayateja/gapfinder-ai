import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { Empty, ErrorBox, Spinner } from "../components/ui.jsx";

const COLORS = ["#4f46e5", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#14b8a6", "#ec4899"];

function LineChart({ series, labels }) {
  const W = 640, H = 240, P = { l: 40, r: 16, t: 14, b: 30 };
  const n = Math.max(labels.length, 2);
  const x = (i) => P.l + (i * (W - P.l - P.r)) / (n - 1);
  const y = (v) => P.t + ((100 - v) * (H - P.t - P.b)) / 100;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Score across attempts">
      {[0, 25, 50, 75, 100].map((g) => (
        <g key={g}>
          <line x1={P.l} x2={W - P.r} y1={y(g)} y2={y(g)} stroke="#e2e8f0" />
          <text x={P.l - 8} y={y(g) + 4} textAnchor="end" fontSize="11" fill="#94a3b8">{g}%</text>
        </g>
      ))}
      <line x1={P.l} x2={W - P.r} y1={y(50)} y2={y(50)} stroke="#fca5a5" strokeDasharray="4 4" />
      <line x1={P.l} x2={W - P.r} y1={y(80)} y2={y(80)} stroke="#6ee7b7" strokeDasharray="4 4" />
      {labels.map((l, i) => <text key={l} x={x(i)} y={H - 8} textAnchor="middle" fontSize="11" fill="#64748b">{l}</text>)}
      {series.map((s, si) => (
        <g key={s.name}>
          <polyline fill="none" stroke={s.color} strokeWidth={s.bold ? 3 : 1.8} points={s.points.map((p) => `${x(p.i)},${y(p.v)}`).join(" ")} />
          {s.points.map((p) => <circle key={p.i} cx={x(p.i)} cy={y(p.v)} r={s.bold ? 4 : 3} fill={s.color}><title>{`${s.name}: ${p.v}%`}</title></circle>)}
        </g>
      ))}
    </svg>
  );
}

export default function Dashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api("/progress").then(setData).catch((e) => setError(e.message)); }, []);

  if (error) return <ErrorBox error={error} />;
  if (!data) return <Spinner label="Loading progress…" />;
  if (data.attempts.length === 0) return <Empty title="No attempts yet">Take your first diagnostic quiz to start tracking progress. <Link className="text-indigo-600 underline" to="/quiz">Take a quiz</Link></Empty>;

  const labels = data.attempts.map((a) => `Attempt ${a.n}`);
  const overall = { name: "Overall", color: "#0f172a", bold: true, points: data.attempts.map((a, i) => ({ i, v: a.score_pct })) };
  const byTopic = data.topics.map((t, k) => ({ name: t.topic, color: COLORS[k % COLORS.length],
    points: t.points.map((p) => ({ i: p.attempt - 1, v: p.accuracy_pct })) }));
  const last = data.attempts[data.attempts.length - 1];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="h1">Progress dashboard</h1>
          <p className="mt-1 text-sm text-slate-500">Dashed lines mark the Weak (50%) and Strong (80%) thresholds.</p>
        </div>
        <Link to="/quiz" className="btn">Retake quiz</Link>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <div className="card py-4"><div className="text-xs text-slate-500">Attempts</div><div className="text-3xl font-bold">{data.attempts.length}</div></div>
        <div className="card py-4"><div className="text-xs text-slate-500">Latest score</div><div className="text-3xl font-bold">{last.score_pct}%</div></div>
        <div className="card py-4">
          <div className="text-xs text-slate-500">Change since first attempt</div>
          <div className={`text-3xl font-bold ${data.improvement > 0 ? "text-emerald-600" : data.improvement < 0 ? "text-red-600" : ""}`}>
            {data.improvement === null ? "—" : `${data.improvement > 0 ? "+" : ""}${data.improvement} pts`}
          </div>
        </div>
      </div>

      <div className="card">
        <h2 className="mb-2 font-semibold">Score across attempts</h2>
        <LineChart labels={labels} series={[...byTopic, overall]} />
        <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs">
          <span className="flex items-center gap-1.5"><i className="h-2 w-4 rounded bg-slate-900" /> Overall</span>
          {byTopic.map((s) => <span key={s.name} className="flex items-center gap-1.5"><i className="h-2 w-4 rounded" style={{ background: s.color }} /> {s.name}</span>)}
        </div>
      </div>

      <div className="card overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
            <tr><th className="px-5 py-3">Topic</th>{labels.map((l) => <th key={l} className="px-3 py-3">{l}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.topics.map((t) => (
              <tr key={t.topic_id}>
                <td className="px-5 py-3 font-medium">{t.topic}</td>
                {data.attempts.map((a) => {
                  const p = t.points.find((q) => q.attempt === a.n);
                  return <td key={a.n} className="px-3 py-3">{p ? `${p.accuracy_pct}%` : "—"}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
