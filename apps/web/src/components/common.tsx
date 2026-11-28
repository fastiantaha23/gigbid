import { useEffect, useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { getJson, useSession } from "../lib/session";

export function Badge({ tone, children, title }: { tone: "good" | "warn" | "bad" | "info" | "muted"; children: ReactNode; title?: string }) {
  return <span className={`badge badge-${tone}`} title={title}>{children}</span>;
}

export function fitTone(f?: number | null) {
  if (f == null) return "muted" as const;
  return f >= 0.6 ? ("good" as const) : f >= 0.3 ? ("warn" as const) : ("bad" as const);
}

export function riskTone(r?: number | null, scam?: boolean) {
  if (scam) return "bad" as const;
  if (r == null) return "muted" as const;
  return r < 0.3 ? ("good" as const) : r < 0.6 ? ("warn" as const) : ("bad" as const);
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return <div className="state" role="status" aria-live="polite"><span className="spinner" aria-hidden /> {label}…</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="state empty">{children}</div>;
}

export function ErrorBox({ error }: { error: string }) {
  return <div className="state error" role="alert">{error}</div>;
}

/** Degraded mode: polls API health; shows a banner when the marketplace is unreachable. */
export function DegradedBanner() {
  const [h, setH] = useState<any>(null);
  useEffect(() => {
    let alive = true;
    const tick = async () => {
      try { const r = await getJson("/api/health", null); if (alive) setH(r); } catch { if (alive) setH({ marketplace: "unavailable", error: "API unreachable" }); }
    };
    tick();
    const id = setInterval(tick, 5000);
    return () => { alive = false; clearInterval(id); };
  }, []);
  if (!h || h.marketplace === "ok") return null;
  return (
    <div className="banner" role="alert" data-testid="degraded-banner">
      <strong>Marketplace unavailable.</strong> New work is queued and will resume automatically when it recovers.
      {h.error ? <span className="muted"> ({String(h.error).slice(0, 90)})</span> : null}
    </div>
  );
}

const LINKS: [string, string][] = [
  ["/inbox", "Inbox"], ["/pipeline", "Pipeline"], ["/messages", "Messages"], ["/runs", "Runs"], ["/analytics", "Analytics"], ["/settings", "Settings"],
];

export function Layout({ children }: { children: ReactNode }) {
  const { signOut, persona } = useSession();
  const [open, setOpen] = useState(false);
  return (
    <div className="shell">
      <header className="top">
        <NavLink to="/inbox" className="brand">GigBid</NavLink>
        <button className="menu-btn" aria-expanded={open} aria-controls="nav" onClick={() => setOpen(!open)}>Menu</button>
        <nav id="nav" className={open ? "open" : ""} aria-label="Main">
          {LINKS.map(([to, label]) => (
            <NavLink key={to} to={to} onClick={() => setOpen(false)} className={({ isActive }) => (isActive ? "active" : "")}>{label}</NavLink>
          ))}
        </nav>
        <div className="who"><span className="muted">{persona}</span> <button className="link" onClick={signOut}>Sign out</button></div>
      </header>
      <DegradedBanner />
      <main id="main">{children}</main>
    </div>
  );
}
