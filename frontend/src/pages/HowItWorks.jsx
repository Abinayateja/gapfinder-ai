import React from "react";

const ROWS = [
  ["Topic map", "Syllabus chunks are fetched from ChromaDB (doc_type = syllabus). Past-paper questions are matched to topics by vector similarity.", "The LLM turns syllabus text into a topic/subtopic JSON tree.", "past_paper_frequency counts come from retrieval, not from the model."],
  ["Diagnostic quiz", "For each topic, the top 3-5 chunks of the student's study material are retrieved (filtered by user_id and doc_type).", "The LLM writes 2-3 questions using only those chunks. It returns the number of the block it used.", "The citation (file, page, section) is attached by our code from chunk metadata, so it cannot be invented."],
  ["Answer evaluation", "The source chunk saved with each question is reused. No new search.", "The LLM explains why an answer is right or wrong, using only that chunk.", "Multiple-choice answers are graded by code, never by the model."],
  ["Gap report", "Quiz results are aggregated per topic with plain arithmetic: Weak < 50%, Medium 50-79%, Strong ≥ 80%.", "The LLM writes a short reason from the missed questions.", "The status comes from the numbers. The model only writes the explanation."],
  ["Revision plan", "Topics are ranked by (1 − accuracy) × (1 + 0.2 × past-paper questions). Time is split by code. Chunks are retrieved for 'read these pages' pointers.", "The LLM writes a one-line focus note per slot from the gap reason.", "The schedule and minutes are deterministic."],
  ["Explain this topic", "The question is embedded and ChromaDB returns the best chunks from the student's material.", "The LLM answers from those chunks and cites [1], [2].", "If nothing relevant is retrieved, the model is not called: the app says the material does not cover it."],
];

export default function HowItWorks() {
  return (
    <div className="space-y-8">
      <div>
        <h1 className="h1">How retrieval and generation are separated</h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-500">Every AI feature runs a two-stage pipeline. Stage A finds passages in <i>your</i> files. Stage B is only allowed to write from those passages.</p>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="card border-indigo-200 bg-indigo-50/50">
          <div className="text-xs font-bold uppercase tracking-wide text-indigo-600">Stage A · Retrieval</div>
          <p className="mt-2 text-sm">Deterministic search. The query is embedded and ChromaDB returns the closest chunks, filtered by <code>user_id</code> and <code>doc_type</code>. Each chunk carries <code>filename</code>, <code>page</code> and <code>section heading</code>. No text is generated here.</p>
        </div>
        <div className="card border-emerald-200 bg-emerald-50/50">
          <div className="text-xs font-bold uppercase tracking-wide text-emerald-600">Stage B · Generation</div>
          <p className="mt-2 text-sm">The LLM gets <b>only</b> the retrieved chunks and the rule: “Use ONLY the provided context. If the answer is not in the context, state that the material does not cover it.” It never sees the rest of the library and is not allowed to use outside knowledge.</p>
        </div>
      </div>

      <div className="card overflow-x-auto p-0">
        <table className="w-full min-w-[760px] text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
            <tr><th className="px-4 py-3">Feature</th><th className="px-4 py-3 text-indigo-600">Retrieval is used for</th><th className="px-4 py-3 text-emerald-600">Generation is used for</th><th className="px-4 py-3">How they stay separate</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100 align-top">
            {ROWS.map((r) => (
              <tr key={r[0]}>
                <td className="px-4 py-3 font-semibold">{r[0]}</td>
                <td className="px-4 py-3 text-slate-600">{r[1]}</td>
                <td className="px-4 py-3 text-slate-600">{r[2]}</td>
                <td className="px-4 py-3 text-slate-600">{r[3]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
