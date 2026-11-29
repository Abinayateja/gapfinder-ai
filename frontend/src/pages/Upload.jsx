import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { ErrorBox, Spinner } from "../components/ui.jsx";

const TYPES = [
  { key: "syllabus", title: "Syllabus", hint: "The list of topics for your exam.", icon: "📋" },
  { key: "study_material", title: "Study material", hint: "Textbook chapters and your notes. Quiz questions come from here.", icon: "📚" },
  { key: "past_paper", title: "Past papers", hint: "Old exam papers. Used to find which topics matter most.", icon: "📝" },
];
const LABEL = { syllabus: "Syllabus", study_material: "Study material", past_paper: "Past paper" };

function UploadCard({ type, busy, onFiles }) {
  const ref = useRef();
  const [over, setOver] = useState(false);
  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); onFiles(type.key, e.dataTransfer.files); }}
      className={`card flex flex-col items-start gap-3 border-2 border-dashed ${over ? "border-indigo-400 bg-indigo-50" : "border-slate-200"}`}>
      <div className="text-2xl">{type.icon}</div>
      <div>
        <h3 className="font-semibold">{type.title}</h3>
        <p className="text-sm text-slate-500">{type.hint}</p>
      </div>
      <input ref={ref} type="file" multiple accept=".pdf,.txt,.md" className="hidden"
        onChange={(e) => { onFiles(type.key, e.target.files); e.target.value = ""; }} />
      <button className="btn-ghost" disabled={busy} onClick={() => ref.current.click()}>Choose PDF / TXT</button>
    </div>
  );
}

export default function Upload() {
  const [docs, setDocs] = useState([]);
  const [topics, setTopics] = useState({ topics: [], past_questions: [] });
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [showQs, setShowQs] = useState(false);

  const refresh = useCallback(async () => {
    const [d, t] = await Promise.all([api("/documents"), api("/topics")]);
    setDocs(d);
    setTopics(t);
  }, []);

  useEffect(() => { refresh().catch((e) => setError(e.message)); }, [refresh]);

  async function upload(type, files) {
    setError(""); setNote("");
    for (const f of files) {
      setBusy(`Reading and indexing ${f.name}…`);
      try {
        const form = new FormData();
        form.append("file", f);
        form.append("doc_type", type);
        const r = await api("/documents", { method: "POST", form });
        if (r.topic_map) setNote(`Topic map built: ${r.topic_map.topics} topics, ${r.topic_map.past_questions} past-paper questions (${r.topic_map.mapped_questions} matched to topics).`);
      } catch (e) {
        setError(`${f.name}: ${e.message}`);
      }
    }
    setBusy("");
    refresh();
  }

  async function loadSample() {
    setError(""); setNote(""); setBusy("Loading sample Physics material and building the topic map…");
    try {
      const r = await api("/demo/load-sample", { method: "POST" });
      setNote(`Sample loaded. ${r.topic_map.topics} topics found, ${r.topic_map.mapped_questions} of ${r.topic_map.past_questions} past-paper questions matched.`);
    } catch (e) { setError(e.message); }
    setBusy(""); refresh();
  }

  async function remove(id) {
    setBusy("Removing…");
    try { await api(`/documents/${id}`, { method: "DELETE" }); } catch (e) { setError(e.message); }
    setBusy(""); refresh();
  }

  async function rebuild() {
    setBusy("Rebuilding topic map…"); setError("");
    try { await api("/topics/build", { method: "POST" }); } catch (e) { setError(e.message); }
    setBusy(""); refresh();
  }

  const maxFreq = Math.max(1, ...topics.topics.map((t) => t.past_paper_frequency));
  const hasStudy = docs.some((d) => d.doc_type === "study_material");

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="h1">Upload your material</h1>
          <p className="mt-1 text-sm text-slate-500">Upload a syllabus, your notes or chapters, and past papers. The app builds a topic map and finds which topics appear most in exams.</p>
        </div>
        <button className="btn-ghost" onClick={loadSample} disabled={!!busy}>✨ Load sample Physics data</button>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        {TYPES.map((t) => <UploadCard key={t.key} type={t} busy={!!busy} onFiles={upload} />)}
      </div>

      {busy && <Spinner label={busy} />}
      <ErrorBox error={error} />
      {note && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{note}</div>}

      <section>
        <h2 className="mb-3 text-lg font-semibold">Your files</h2>
        {docs.length === 0 ? (
          <p className="text-sm text-slate-500">No files yet. Upload some, or press “Load sample Physics data”.</p>
        ) : (
          <div className="card divide-y divide-slate-100 p-0">
            {docs.map((d) => (
              <div key={d.id} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
                <div className="min-w-0">
                  <div className="truncate font-medium">{d.filename}</div>
                  <div className="text-xs text-slate-500">{LABEL[d.doc_type]} · {d.pages} page(s) · {d.chunks} searchable chunks</div>
                </div>
                <button className="text-xs text-red-600 hover:underline" onClick={() => remove(d.id)}>Remove</button>
              </div>
            ))}
          </div>
        )}
      </section>

      <section>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-lg font-semibold">Topic map and exam weightage</h2>
          {topics.topics.length > 0 && <button className="btn-ghost" onClick={rebuild} disabled={!!busy}>Rebuild</button>}
        </div>
        {topics.topics.length === 0 ? (
          <p className="text-sm text-slate-500">Upload a syllabus to see your topic map.</p>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {topics.topics.map((t) => (
              <div key={t.id} className="card">
                <div className="flex items-center justify-between gap-3">
                  <h3 className="font-semibold">{t.name}</h3>
                  <span className="whitespace-nowrap text-xs text-slate-500">{t.past_paper_frequency} past-paper Q</span>
                </div>
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-indigo-500" style={{ width: `${(100 * t.past_paper_frequency) / maxFreq}%` }} />
                </div>
                {t.subtopics.length > 0 && (
                  <ul className="mt-3 space-y-1 text-sm text-slate-600">
                    {t.subtopics.map((s) => (
                      <li key={s.id} className="flex justify-between gap-2">
                        <span>· {s.name}</span>
                        {s.past_paper_frequency > 0 && <span className="text-xs text-slate-400">{s.past_paper_frequency}</span>}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>
        )}
        {topics.past_questions.length > 0 && (
          <div className="mt-4">
            <button className="text-sm text-indigo-600 hover:underline" onClick={() => setShowQs(!showQs)}>
              {showQs ? "Hide" : "Show"} how past-paper questions were matched to topics ({topics.past_questions.length})
            </button>
            {showQs && (
              <div className="card mt-2 divide-y divide-slate-100 p-0 text-sm">
                {topics.past_questions.map((q, i) => (
                  <div key={i} className="flex flex-col gap-1 px-5 py-2.5 md:flex-row md:items-center md:justify-between">
                    <span className="text-slate-700">{q.text}</span>
                    <span className="whitespace-nowrap rounded bg-indigo-50 px-2 py-0.5 text-xs text-indigo-700">{q.subtopic || q.topic || "unmatched"}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      {topics.topics.length > 0 && (
        <div className="flex items-center justify-between rounded-xl bg-indigo-600 px-6 py-4 text-white">
          <p className="text-sm">{hasStudy ? "Ready. Take the diagnostic quiz to find your weak spots." : "Add study material (notes or chapters) so the quiz can be generated."}</p>
          {hasStudy && <Link to="/quiz" className="rounded-lg bg-white px-4 py-2 text-sm font-semibold text-indigo-700 hover:bg-indigo-50">Start diagnostic quiz →</Link>}
        </div>
      )}
    </div>
  );
}
