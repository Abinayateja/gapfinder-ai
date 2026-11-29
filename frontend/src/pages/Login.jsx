import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, setSession } from "../api.js";
import { ErrorBox } from "../components/ui.jsx";

export default function Login() {
  const nav = useNavigate();
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("student@demo.com");
  const [password, setPassword] = useState("demo123");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const data = await api(mode === "login" ? "/auth/login" : "/auth/register", {
        method: "POST",
        body: mode === "login" ? { email, password } : { email, password, name },
      });
      setSession(data.token, data.user);
      nav("/upload");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center bg-gradient-to-br from-indigo-50 via-white to-slate-100 px-4">
      <div className="w-full max-w-md">
        <div className="mb-6 text-center">
          <span className="mx-auto mb-3 grid h-12 w-12 place-items-center rounded-2xl bg-indigo-600 text-xl font-bold text-white">G</span>
          <h1 className="h1">GapFinder AI</h1>
          <p className="mt-1 text-sm text-slate-500">Find what you don't know you don't know.</p>
        </div>
        <form onSubmit={submit} className="card space-y-4">
          {mode === "register" && (
            <div>
              <label className="mb-1 block text-sm font-medium">Name</label>
              <input className="input" value={name} onChange={(e) => setName(e.target.value)} />
            </div>
          )}
          <div>
            <label className="mb-1 block text-sm font-medium">Email</label>
            <input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium">Password</label>
            <input className="input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
          <ErrorBox error={error} />
          <button className="btn w-full" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Log in" : "Create account"}</button>
          <button type="button" className="w-full text-center text-sm text-indigo-600 hover:underline"
            onClick={() => setMode(mode === "login" ? "register" : "login")}>
            {mode === "login" ? "New here? Create an account" : "Have an account? Log in"}
          </button>
        </form>
        <div className="mt-4 rounded-lg border border-indigo-100 bg-indigo-50 px-4 py-3 text-center text-sm text-indigo-800">
          Demo login (pre-filled): <b>student@demo.com</b> / <b>demo123</b>
        </div>
      </div>
    </div>
  );
}
