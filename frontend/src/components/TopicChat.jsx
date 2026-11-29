import React, { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { SourceBadge } from "./ui.jsx";

export default function TopicChat({ open, topicId, topicName, onClose }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef();

  useEffect(() => { setMessages([]); }, [topicId]);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, busy]);

  async function send(text) {
    const message = (text ?? input).trim();
    if (!message || busy) return;
    const history = messages.map((m) => ({ role: m.role, content: m.content }));
    setMessages((m) => [...m, { role: "user", content: message }]);
    setInput(""); setBusy(true);
    try {
      const r = await api("/chat", { method: "POST", body: { message, topic_id: topicId, history } });
      setMessages((m) => [...m, { role: "assistant", content: r.answer, sources: r.sources, grounded: r.grounded }]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", content: e.message, grounded: false }]);
    }
    setBusy(false);
  }

  if (!open) return null;
  const starters = topicName ? [`Explain ${topicName} simply`, `What are the key points of ${topicName}?`] : ["What is an adiabatic process?"];

  return (
    <aside className="fixed inset-y-0 right-0 z-30 flex w-full max-w-md flex-col border-l border-slate-200 bg-white shadow-2xl">
      <div className="flex items-start justify-between border-b border-slate-200 px-5 py-4">
        <div>
          <h2 className="font-semibold">Explain this topic</h2>
          <p className="text-xs text-slate-500">{topicName ? `Topic: ${topicName} · ` : ""}Answers come only from your uploaded material.</p>
        </div>
        <button onClick={onClose} className="rounded p-1 text-slate-500 hover:bg-slate-100" aria-label="Close">✕</button>
      </div>
      <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4">
        {messages.length === 0 && (
          <div className="space-y-2">
            <p className="text-sm text-slate-500">Ask anything about your material. If it isn't covered, I'll say so instead of guessing.</p>
            {starters.map((s) => <button key={s} onClick={() => send(s)} className="block w-full rounded-lg border border-slate-200 px-3 py-2 text-left text-sm hover:bg-slate-50">{s}</button>)}
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={m.role === "user" ? "text-right" : ""}>
            <div className={`inline-block max-w-full whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-left text-sm ${m.role === "user" ? "bg-indigo-600 text-white" : m.grounded === false ? "bg-amber-50 text-amber-800 ring-1 ring-amber-200" : "bg-slate-100"}`}>
              {m.content}
            </div>
            {m.sources?.length > 0 && (
              <div className="mt-2 space-y-1.5">
                {m.sources.map((s) => (
                  <details key={s.n} className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs">
                    <summary className="cursor-pointer"><span className="mr-1 font-semibold">[{s.n}]</span><SourceBadge citation={s.citation} section={s.section} /></summary>
                    <p className="mt-1.5 text-slate-500">“{s.excerpt}…”</p>
                  </details>
                ))}
              </div>
            )}
          </div>
        ))}
        {busy && <p className="text-sm text-slate-400">Searching your material…</p>}
        <div ref={end} />
      </div>
      <form onSubmit={(e) => { e.preventDefault(); send(); }} className="flex gap-2 border-t border-slate-200 p-4">
        <input className="input" placeholder="Ask about this topic…" value={input} onChange={(e) => setInput(e.target.value)} />
        <button className="btn" disabled={busy || !input.trim()}>Send</button>
      </form>
    </aside>
  );
}
