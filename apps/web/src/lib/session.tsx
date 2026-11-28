import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import { makeClient } from "./api";

type Session = { token: string | null; persona: string | null; onboarded: boolean };
type Ctx = Session & {
  api: ReturnType<typeof makeClient>;
  signIn: (s: Session) => void;
  signOut: () => void;
  setOnboarded: () => void;
};

const SessionCtx = createContext<Ctx | null>(null);

function load(): Session {
  try {
    const raw = localStorage.getItem("gigbid.session");
    if (raw) return JSON.parse(raw);
  } catch {
    /* storage blocked: start signed out */
  }
  return { token: null, persona: null, onboarded: false };
}

function save(s: Session) {
  try {
    localStorage.setItem("gigbid.session", JSON.stringify(s));
  } catch {
    /* ignore */
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [s, setS] = useState<Session>(load);
  const api = useMemo(() => makeClient(s.token), [s.token]);
  const value: Ctx = {
    ...s,
    api,
    signIn: (n) => { save(n); setS(n); },
    signOut: () => { save({ token: null, persona: null, onboarded: false }); setS({ token: null, persona: null, onboarded: false }); },
    setOnboarded: () => { const n = { ...s, onboarded: true }; save(n); setS(n); },
  };
  return <SessionCtx.Provider value={value}>{children}</SessionCtx.Provider>;
}

export function useSession(): Ctx {
  const c = useContext(SessionCtx);
  if (!c) throw new Error("SessionProvider missing");
  return c;
}

/** Untyped helper for endpoints that return free-form dicts (analytics, traces, runs). */
export async function getJson<T = any>(path: string, token: string | null, init?: RequestInit): Promise<T> {
  const r = await fetch(path, { ...init, headers: { "Content-Type": "application/json", ...(token ? { Authorization: "Bearer " + token } : {}), ...(init?.headers || {}) } });
  if (!r.ok) {
    let detail = r.statusText;
    try { detail = (await r.json()).detail ?? detail; } catch { /* not json */ }
    throw new Error(`${r.status}: ${typeof detail === "string" ? detail : JSON.stringify(detail)}`);
  }
  return r.json();
}
