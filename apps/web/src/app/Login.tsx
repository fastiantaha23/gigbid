import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useSession } from "../lib/session";

export default function Login() {
  const { api, signIn, token, onboarded } = useSession();
  const nav = useNavigate();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [persona, setPersona] = useState<"ai_ml" | "fullstack" | "data_analyst">("ai_ml");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (token) return <Navigate to={onboarded ? "/inbox" : "/onboarding"} replace />;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null);
    const res = mode === "login"
      ? await api.POST("/api/auth/login", { body: { email, password } })
      : await api.POST("/api/auth/register", { body: { email, password, persona } });
    setBusy(false);
    if (res.error || !res.data) { setErr((res.error as any)?.detail ? String((res.error as any).detail) : "Sign-in failed"); return; }
    signIn({ token: res.data.token, persona: res.data.persona, onboarded: res.data.onboarded });
    nav(res.data.onboarded ? "/inbox" : "/onboarding");
  }

  return (
    <div className="center">
      <form className="card auth" onSubmit={submit} aria-labelledby="auth-title">
        <h1 id="auth-title">GigBid</h1>
        <p className="muted">Your freelance copilot. It finds, checks and drafts; you decide what gets sent.</p>
        <label>Email<input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
        <label>Password<input type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} value={password} onChange={(e) => setPassword(e.target.value)} minLength={6} required /></label>
        {mode === "register" && (
          <label>Persona
            <select value={persona} onChange={(e) => setPersona(e.target.value as any)}>
              <option value="ai_ml">AI/ML engineer</option><option value="fullstack">Full-stack web developer</option><option value="data_analyst">Data analyst</option>
            </select>
          </label>
        )}
        {err && <div className="state error" role="alert">{err}</div>}
        <button className="primary" disabled={busy} type="submit">{mode === "login" ? "Sign in" : "Create account"}</button>
        <button type="button" className="link" onClick={() => setMode(mode === "login" ? "register" : "login")}>
          {mode === "login" ? "New here? Create an account" : "Have an account? Sign in"}
        </button>
      </form>
    </div>
  );
}
