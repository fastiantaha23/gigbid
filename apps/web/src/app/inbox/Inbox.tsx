import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Badge, Empty, ErrorBox, Loading, fitTone, riskTone } from "../../components/common";
import { RunTimeline } from "../../components/RunTimeline";
import { useSession } from "../../lib/session";
import type { Schemas } from "../../lib/api";

type Card = Schemas["JobCard"];

export default function Inbox() {
  const { api } = useSession();
  const nav = useNavigate();
  const [items, setItems] = useState<Card[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [filter, setFilter] = useState({ status: "", minFit: "", hideScams: false });
  const [scouting, setScouting] = useState(false);
  const [run, setRun] = useState<{ id: string; job: string } | null>(null);

  const load = useCallback(async () => {
    const r = await api.GET("/api/jobs", { params: { query: { status: filter.status || undefined, min_fit: filter.minFit ? +filter.minFit : undefined, hide_scams: filter.hideScams } } });
    if (r.error) setErr(String((r.error as any).detail ?? "failed to load")); else { setErr(null); setItems(r.data.items); }
  }, [api, filter]);

  useEffect(() => { load(); const id = setInterval(load, 6000); return () => clearInterval(id); }, [load]);

  async function scout() {
    setScouting(true);
    const r = await api.POST("/api/jobs/scout");
    setScouting(false);
    if ((r as any).error) setErr(String((r as any).error.detail)); else load();
  }
  async function analyze(jobId: string) {
    const r = await api.POST("/api/jobs/{job_id}/analyze", { params: { path: { job_id: jobId } } });
    if (r.data?.run_id) setRun({ id: r.data.run_id, job: jobId });
  }
  async function skip(jobId: string) {
    await api.POST("/api/jobs/{job_id}/skip", { params: { path: { job_id: jobId } } });
    load();
  }

  return (
    <div className="page">
      <div className="row between wrap">
        <h1>Job inbox</h1>
        <button className="primary" onClick={scout} disabled={scouting}>{scouting ? "Scouting…" : "Scout now"}</button>
      </div>
      <div className="row wrap filters" role="group" aria-label="Filters">
        <label>Status
          <select value={filter.status} onChange={(e) => setFilter({ ...filter, status: e.target.value })}>
            <option value="">All</option><option value="awaiting_approval">Awaiting approval</option><option value="queued">Queued</option>
            <option value="skipped">Skipped</option><option value="watch">Watch</option><option value="submitted">Submitted</option>
          </select>
        </label>
        <label>Min fit<input type="number" step="0.1" min="0" max="1" value={filter.minFit} onChange={(e) => setFilter({ ...filter, minFit: e.target.value })} /></label>
        <label className="check"><input type="checkbox" checked={filter.hideScams} onChange={(e) => setFilter({ ...filter, hideScams: e.target.checked })} /> Hide scams</label>
      </div>
      {run && (
        <div className="card">
          <div className="row between"><strong>Analysing {run.job}</strong><button className="link" onClick={() => setRun(null)}>Close</button></div>
          <RunTimeline runId={run.id} compact onEnd={() => { load(); }} />
          <Link to={`/jobs/${run.job}`}>Open job</Link>
        </div>
      )}
      {err && <ErrorBox error={err} />}
      {!items ? <Loading label="Loading jobs" /> : items.length === 0 ? <Empty>No jobs yet. Press “Scout now” to run your saved searches.</Empty> : (
        <ul className="cards" data-testid="inbox-list">
          {items.map((j) => (
            <li key={j.job_id} className="card job" data-testid={`job-${j.job_id}`}>
              <div className="row between wrap">
                <Link to={`/jobs/${j.job_id}`} className="title">{j.title ?? j.job_id}</Link>
                <span className="muted">{j.status}</span>
              </div>
              <div className="row wrap gap">
                <Badge tone={fitTone(j.fit)} title="Fit score">fit {j.fit != null ? j.fit.toFixed(2) : "–"}</Badge>
                <Badge tone={riskTone(j.risk, j.is_scam)} title={(j.risk_flags || []).join(", ")}>{j.is_scam ? "SCAM" : `risk ${j.risk != null ? j.risk.toFixed(2) : "–"}`}</Badge>
                {(j.risk_flags || []).includes("prompt_injection") && <Badge tone="warn">injection ignored</Badge>}
                {j.action && <Badge tone={j.action === "bid" ? "good" : j.action === "watch" ? "warn" : "muted"}>{j.action}</Badge>}
                {j.price != null && <span>${j.price}</span>}
                {j.connects_cost != null && <span className="muted">{j.connects_cost} Connects</span>}
              </div>
              {j.reasons?.[0] && <p className="muted small">{j.reasons[0]}</p>}
              <div className="row gap">
                {j.status === "awaiting_approval" && <button className="primary" onClick={() => nav(`/studio/${j.job_id}`)}>Review proposal</button>}
                {["queued", "queued_degraded", "dead_letter", "needs_attention"].includes(j.status || "") && <button onClick={() => analyze(j.job_id)}>Analyse</button>}
                {j.status !== "submitted" && j.status !== "skipped_by_user" && <button className="link" onClick={() => skip(j.job_id)}>Skip</button>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
