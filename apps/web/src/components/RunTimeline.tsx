import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useSession } from "../lib/session";

type Ev = { seq: number; node: string; ts: number; status?: string; latency_s?: number; tokens?: number; [k: string]: any };

/** Live node-by-node progress streamed over SSE from the LangGraph run. */
export function RunTimeline({ runId, onEnd, compact }: { runId: string; onEnd?: (status?: string) => void; compact?: boolean }) {
  const { token } = useSession();
  const [events, setEvents] = useState<Ev[]>([]);
  const [done, setDone] = useState(false);
  const ended = useRef(false);
  useEffect(() => {
    setEvents([]); setDone(false); ended.current = false;
    const es = new EventSource(`/api/runs/${runId}/stream?token=${encodeURIComponent(token || "")}`);
    es.addEventListener("node", (m) => {
      const e = JSON.parse((m as MessageEvent).data) as Ev;
      setEvents((xs) => (xs.some((x) => x.seq === e.seq) ? xs : [...xs, e]));
      if (e.node === "end" && !ended.current) { ended.current = true; setDone(true); es.close(); onEnd?.(e.status); }
    });
    es.onerror = () => { /* browser retries automatically */ };
    return () => es.close();
  }, [runId, token]);
  const t0 = events[0]?.ts ?? 0;
  const start = events.find((e) => e.node === "start");
  return (
    <div className="timeline" aria-live="polite" data-testid="run-timeline">
      <ol>
        {events.filter((e) => e.node !== "start").map((e) => (
          <li key={e.seq} className={`tl tl-${e.node}`}>
            <span className="tl-node">{e.node}</span>
            <span className="muted">+{(e.ts - t0).toFixed(1)}s</span>
            {e.latency_s != null && <span className="muted"> · {e.latency_s}s</span>}
            {e.tokens ? <span className="muted"> · {e.tokens} tok</span> : null}
            {!compact && <Summary e={e} />}
          </li>
        ))}
        {!done && <li className="tl tl-live"><span className="spinner" aria-hidden /> running…</li>}
      </ol>
      {start?.trace_id && <p className="muted">Trace: <Link to={`/runs/${runId}`}>{String(start.trace_id).slice(0, 12)}…</Link></p>}
    </div>
  );
}

function Summary({ e }: { e: Ev }) {
  const bits: string[] = [];
  if (e.decision) bits.push(`decision: ${e.decision.action} - ${(e.decision.reasons || [])[0] ?? ""}`);
  if (e.fit_report) bits.push(`fit ${e.fit_report.score}`);
  if (e.risk_report) bits.push(`risk ${e.risk_report.score}${e.risk_report.is_scam ? " (scam)" : ""}`);
  if (e.price_quote) bits.push(`$${e.price_quote.amount}, ${e.price_quote.connects_cost} Connects`);
  if (e.critiques) { const c = e.critiques[e.critiques.length - 1]; bits.push(c.passed ? "critic: pass" : `critic: revise - ${c.reasons.join("; ")}`); }
  if (e.compliance) bits.push(e.compliance.allowed ? `compliance ok${e.compliance.removed?.length ? ` (removed ${e.compliance.removed.length})` : ""}` : `blocked: ${e.compliance.blocked_reason}`);
  if (e.submission) bits.push(`submitted ${e.submission.proposal_id}`);
  if (e.error) bits.push(`error: ${e.error}`);
  if (e.status && !bits.length) bits.push(e.status);
  return bits.length ? <div className="tl-sum">{bits.join(" · ")}</div> : null;
}
