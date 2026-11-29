import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { Bar, Empty, ErrorBox, Spinner, STATUS, StatusChip } from "../components/ui.jsx";
import { useChat } from "../chatContext.js";

const TILES = [["weak", "Weak", "Needs serious work"], ["medium", "Medium", "Partly understood"], ["strong", "Strong", "Already good"], ["untested", "Untested", "Not tested yet"]];

export default function GapReport() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const { openChat } = useChat();

  useEffect(() => { api("/gap-report").then(setData).catch((e) => setError(e.message)); }, []);

  if (error) return <ErrorBox error={error} />;
  if (!data) return <Spinner label="Loading gap report…" />;
  if (data.topics.length === 0) return <Empty title="No topics yet">Upload a syllabus and study material, then take a quiz. <Link className="text-indigo-600 underline" to="/upload">Go to upload</Link></Empty>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="h1">Your gap report</h1>
          <p className="mt-1 text-sm text-slate-500">{data.attempts ? `Based on your ${data.attempts} quiz attempt(s). Each topic shows its most recent result.` : "You have not taken a quiz yet. Topics that appear in past papers are shown as Weak until tested."}</p>
        </div>
        <div className="flex gap-2">
          <Link to="/quiz" className="btn">Take / retake quiz</Link>
          <Link to="/plan" className="btn-ghost">Revision plan →</Link>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {TILES.map(([k, status, sub]) => (
          <div key={k} className="card py-4">
            <div className="flex items-center gap-2 text-sm font-semibold">{STATUS[status].emoji} {status}</div>
            <div className="mt-1 text-3xl font-bold">{data.summary[k]}</div>
            <div className="text-xs text-slate-500">{sub}</div>
          </div>
        ))}
      </div>

      <div className="space-y-3">
        {data.topics.map((t) => (
          <div key={t.id} className="card">
            <div className="flex flex-wrap items-center gap-3">
              <h3 className="text-base font-semibold">{t.name}</h3>
              <StatusChip status={t.status} />
              {t.trend !== null && (
                <span className={`text-xs font-semibold ${t.trend >= 0 ? "text-emerald-600" : "text-red-600"}`}>
                  {t.trend >= 0 ? "▲" : "▼"} {Math.abs(t.trend)} pts since last attempt
                </span>
              )}
              <span className="ml-auto text-xs text-slate-500">
                {t.past_paper_frequency} past-paper Q · priority {t.priority_score}
              </span>
            </div>
            <div className="mt-3 flex items-center gap-3">
              <div className="flex-1"><Bar pct={t.accuracy_pct} status={t.status} /></div>
              <span className="w-24 text-right text-sm font-medium">{t.accuracy_pct === null ? "not tested" : `${t.accuracy_pct}% (${t.correct}/${t.total})`}</span>
            </div>
            <p className="mt-3 text-sm text-slate-700">{t.reason}</p>
            {t.review.length > 0 && (
              <p className="mt-2 text-xs text-slate-500">
                Review: {t.review.map((r) => `${r.citation}${r.section ? ` (${r.section})` : ""}`).join(" · ")}
              </p>
            )}
            <div className="mt-3">
              <button className="btn-ghost" onClick={() => openChat(t.id, t.name)}>💬 Explain this topic</button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
