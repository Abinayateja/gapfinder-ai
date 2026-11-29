import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { ErrorBox, SourceBadge, Spinner } from "../components/ui.jsx";

const VERDICT = {
  correct: "border-emerald-300 bg-emerald-50",
  partial: "border-amber-300 bg-amber-50",
  incorrect: "border-red-300 bg-red-50",
};

export default function Quiz() {
  const [topics, setTopics] = useState([]);
  const [selected, setSelected] = useState([]);
  const [perTopic, setPerTopic] = useState(3);
  const [quiz, setQuiz] = useState(null);
  const [answers, setAnswers] = useState({});
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api("/topics").then((r) => {
      setTopics(r.topics);
      setSelected(r.topics.map((t) => t.id));
    }).catch((e) => setError(e.message));
  }, []);

  const toggle = (id) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  async function generate() {
    setError(""); setResult(null); setQuiz(null); setAnswers({});
    setBusy("Retrieving passages from your material and generating questions…");
    try {
      setQuiz(await api("/quiz/generate", { method: "POST", body: { topic_ids: selected, per_topic: perTopic } }));
    } catch (e) { setError(e.message); }
    setBusy("");
  }

  async function submit() {
    setError(""); setBusy("Checking your answers…");
    try {
      setResult(await api(`/quiz/${quiz.attempt_id}/submit`, { method: "POST", body: { answers } }));
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) { setError(e.message); }
    setBusy("");
  }

  const answered = quiz ? quiz.questions.filter((q) => (answers[q.id] || "").trim()).length : 0;

  if (result) {
    return (
      <div className="space-y-6">
        <div className="card flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="h1">Result: {result.score_pct}%</h1>
            <p className="text-sm text-slate-500">{result.correct} of {result.total} points. Partly right short answers count as half.</p>
            {result.plan_updated && <p className="mt-1 text-sm font-medium text-emerald-700">Your revision plan was updated automatically.</p>}
          </div>
          <div className="flex gap-2">
            <Link to="/gap-report" className="btn">See my gap report →</Link>
            <button className="btn-ghost" onClick={() => { setResult(null); setQuiz(null); }}>New quiz</button>
          </div>
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          {result.topic_results.map((t) => (
            <div key={t.topic_id} className="card py-3">
              <div className="flex justify-between text-sm font-semibold"><span>{t.topic}</span><span>{t.accuracy_pct}%</span></div>
              <p className="mt-1 text-xs text-slate-500">{t.reason}</p>
            </div>
          ))}
        </div>
        <div className="space-y-4">
          {result.questions.map((q, i) => (
            <div key={q.id} className={`rounded-xl border p-5 ${VERDICT[q.verdict]}`}>
              <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded bg-white/70 px-2 py-0.5 font-semibold">Q{i + 1} · {q.topic}</span>
                <SourceBadge citation={q.citation} section={q.section} />
                <span className="ml-auto font-semibold uppercase tracking-wide">{q.verdict}</span>
              </div>
              <p className="font-medium">{q.question}</p>
              {q.type === "mcq" && (
                <ul className="mt-2 space-y-1 text-sm">
                  {q.options.map((o, k) => {
                    const L = "ABCD"[k];
                    const right = L === q.correct_answer.trim().toUpperCase()[0];
                    const mine = L === (q.user_answer || "").toUpperCase()[0];
                    return <li key={L} className={right ? "font-semibold text-emerald-700" : mine ? "text-red-700 line-through" : ""}>{L}) {o} {right && "✓"} {mine && !right && "(your answer)"}</li>;
                  })}
                </ul>
              )}
              {q.type === "short" && <p className="mt-2 text-sm"><span className="text-slate-500">Your answer:</span> {q.user_answer || <i>blank</i>}</p>}
              <p className="mt-3 text-sm text-slate-700">{q.feedback}</p>
            </div>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="h1">Diagnostic quiz</h1>
        <p className="mt-1 text-sm text-slate-500">Every question is generated from passages retrieved from your own material, and shows where it came from.</p>
      </div>

      {!quiz && (
        <div className="card space-y-5">
          <div>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="font-semibold">Topics to test</h2>
              <button className="text-xs text-indigo-600 hover:underline" onClick={() => setSelected(selected.length === topics.length ? [] : topics.map((t) => t.id))}>
                {selected.length === topics.length ? "Clear all" : "Select all"}
              </button>
            </div>
            {topics.length === 0 ? (
              <p className="text-sm text-slate-500">No topics yet. <Link className="text-indigo-600 underline" to="/upload">Upload a syllabus first.</Link></p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {topics.map((t) => (
                  <button key={t.id} onClick={() => toggle(t.id)}
                    className={`rounded-full border px-3 py-1 text-sm ${selected.includes(t.id) ? "border-indigo-500 bg-indigo-50 text-indigo-700" : "border-slate-300 text-slate-600"}`}>
                    {t.name}
                  </button>
                ))}
              </div>
            )}
          </div>
          <div className="flex items-center gap-3 text-sm">
            <span className="font-medium">Questions per topic</span>
            {[2, 3].map((n) => (
              <button key={n} onClick={() => setPerTopic(n)} className={`rounded-lg border px-3 py-1 ${perTopic === n ? "border-indigo-500 bg-indigo-50 text-indigo-700" : "border-slate-300"}`}>{n}</button>
            ))}
            <span className="text-xs text-slate-400">{perTopic === 3 ? "2 multiple-choice + 1 short answer" : "2 multiple-choice"}</span>
          </div>
          <button className="btn" disabled={!selected.length || !!busy} onClick={generate}>Generate quiz</button>
        </div>
      )}

      {busy && <Spinner label={busy} />}
      <ErrorBox error={error} />

      {quiz && (
        <>
          {quiz.not_covered.length > 0 && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
              Your material does not cover: <b>{quiz.not_covered.join(", ")}</b>. These topics were skipped. Upload notes for them to test them.
            </div>
          )}
          <div className="space-y-4">
            {quiz.questions.map((q, i) => (
              <div key={q.id} className="card">
                <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
                  <span className="rounded bg-slate-100 px-2 py-0.5 font-semibold text-slate-600">Q{i + 1} · {q.topic}</span>
                  <SourceBadge citation={q.citation} section={q.section} />
                </div>
                <p className="font-medium">{q.question}</p>
                {q.type === "mcq" ? (
                  <div className="mt-3 space-y-2">
                    {q.options.map((o, k) => {
                      const L = "ABCD"[k];
                      return (
                        <label key={L} className={`flex cursor-pointer items-start gap-3 rounded-lg border px-3 py-2 text-sm ${answers[q.id] === L ? "border-indigo-500 bg-indigo-50" : "border-slate-200 hover:bg-slate-50"}`}>
                          <input type="radio" name={`q${q.id}`} className="mt-1" checked={answers[q.id] === L} onChange={() => setAnswers({ ...answers, [q.id]: L })} />
                          <span><b>{L}.</b> {o}</span>
                        </label>
                      );
                    })}
                  </div>
                ) : (
                  <textarea className="input mt-3" rows={3} placeholder="Write your answer in your own words…" value={answers[q.id] || ""}
                    onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />
                )}
              </div>
            ))}
          </div>
          <div className="sticky bottom-4 flex items-center justify-between rounded-xl border border-slate-200 bg-white px-5 py-3 shadow-lg">
            <span className="text-sm text-slate-500">{answered} of {quiz.questions.length} answered</span>
            <button className="btn" disabled={!!busy || answered === 0} onClick={submit}>Submit answers</button>
          </div>
        </>
      )}
    </div>
  );
}
