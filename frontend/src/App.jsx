import React, { useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { api, clearSession, getToken, getUser } from "./api.js";
import Login from "./pages/Login.jsx";
import Upload from "./pages/Upload.jsx";
import Quiz from "./pages/Quiz.jsx";
import GapReport from "./pages/GapReport.jsx";
import RevisionPlan from "./pages/RevisionPlan.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import HowItWorks from "./pages/HowItWorks.jsx";
import TopicChat from "./components/TopicChat.jsx";
import { ChatContext } from "./chatContext.js";

const NAV = [
  ["/upload", "1 · Upload"],
  ["/quiz", "2 · Quiz"],
  ["/gap-report", "3 · Gap report"],
  ["/plan", "4 · Revision plan"],
  ["/dashboard", "5 · Progress"],
  ["/how-it-works", "How it works"],
];

function Layout({ children }) {
  const nav = useNavigate();
  const [status, setStatus] = useState(null);
  const [chat, setChat] = useState({ open: false, topicId: null, topicName: null });
  const user = getUser();

  useEffect(() => {
    api("/status").then(setStatus).catch(() => {});
  }, []);

  const openChat = (topicId = null, topicName = null) => setChat({ open: true, topicId, topicName });

  return (
    <ChatContext.Provider value={{ openChat }}>
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <div className="flex items-center gap-2">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-indigo-600 text-sm font-bold text-white">G</span>
            <span className="font-bold text-slate-900">GapFinder AI</span>
          </div>
          <nav className="flex flex-1 flex-wrap items-center gap-1">
            {NAV.map(([to, label]) => (
              <NavLink key={to} to={to}
                className={({ isActive }) => `rounded-md px-3 py-1.5 text-sm font-medium ${isActive ? "bg-indigo-50 text-indigo-700" : "text-slate-600 hover:bg-slate-100"}`}>
                {label}
              </NavLink>
            ))}
          </nav>
          {status && (
            <span title={status.llm === "gemini" ? `Gemini (${status.model})` : "No GEMINI_API_KEY found: using offline fallbacks"}
              className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset ${status.llm === "gemini" ? "bg-emerald-50 text-emerald-700 ring-emerald-200" : "bg-amber-50 text-amber-700 ring-amber-200"}`}>
              {status.llm === "gemini" ? "AI: Gemini" : "AI: offline mode"}
            </span>
          )}
          <button className="btn-ghost" onClick={() => openChat()}>💬 Ask my material</button>
          <button className="text-sm text-slate-500 hover:text-slate-800"
            onClick={() => { clearSession(); nav("/login"); }}>
            {user?.email || "user"} · Logout
          </button>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8">{children}</main>
      <TopicChat open={chat.open} topicId={chat.topicId} topicName={chat.topicName}
        onClose={() => setChat((c) => ({ ...c, open: false }))} />
    </ChatContext.Provider>
  );
}

function Protected({ children }) {
  if (!getToken()) return <Navigate to="/login" replace />;
  return <Layout>{children}</Layout>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/upload" element={<Protected><Upload /></Protected>} />
      <Route path="/quiz" element={<Protected><Quiz /></Protected>} />
      <Route path="/gap-report" element={<Protected><GapReport /></Protected>} />
      <Route path="/plan" element={<Protected><RevisionPlan /></Protected>} />
      <Route path="/dashboard" element={<Protected><Dashboard /></Protected>} />
      <Route path="/how-it-works" element={<Protected><HowItWorks /></Protected>} />
      <Route path="*" element={<Navigate to="/upload" replace />} />
    </Routes>
  );
}
