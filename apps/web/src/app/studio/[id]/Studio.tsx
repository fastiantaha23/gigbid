import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApprovalPanel, type ApprovalAction } from "../../../components/ApprovalPanel";
import { Badge, Empty, ErrorBox, Loading } from "../../../components/common";
import { EvidenceHover, type ClaimView } from "../../../components/EvidenceHover";
import { RunTimeline } from "../../../components/RunTimeline";
import { getJson, useSession } from "../../../lib/session";

export default function Studio() {
  const { id } = useParams();
  const { token } = useSession();
  const [d, setD] = useState<any>(null);
  const [text, setText] = useState("");
  const [claims, setClaims] = useState<ClaimView[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [run, setRun] = useState<string | null>(null);
  const [result, setResult] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const r = await getJson(`/api/jobs/${id}`, token);
      setD(r);
      if (r.pending_approval) { setText(r.pending_approval.draft.cover_letter); setClaims(r.pending_approval.claims); }
    } catch (e) { setErr(String(e)); }
  }, [id, token]);
  useEffect(() => { load(); }, [load]);

  async function decide(a: ApprovalAction) {
    setBusy(true); setErr(null);
    try {
      const r = await getJson(`/api/approvals/proposal/${id}`, token, { method: "POST", body: JSON.stringify(a) });
      setRun(r.run_id);
    } catch (e) { setErr(String(e)); setBusy(false); }
  }
  async function regenerate(i: number) {
    setBusy(true);
    try { const r = await getJson(`/api/proposals/${id}/regenerate`, token, { method: "POST", body: JSON.stringify({ paragraph: i }) }); setText(r.text); setClaims(r.claims); }
    catch (e) { setErr(String(e)); }
    setBusy(false);
  }
  async function recheck() {
    try { const r = await getJson(`/api/proposals/${id}/check`, token, { method: "POST", body: JSON.stringify({ text }) }); setClaims(r.claims); } catch (e) { setErr(String(e)); }
  }

  if (err && !d) return <div className="page"><ErrorBox error={err} /></div>;
  if (!d) return <div className="page"><Loading label="Loading draft" /></div>;
  const p = d.pending_approval;
  if (!p && !run) {
    const sub = d.values?.submission;
    return <div className="page"><h1>Proposal studio</h1>
      {sub ? <div className="card" data-testid="submitted"><Badge tone="good">submitted</Badge> Proposal <code>{sub.proposal_id}</code> sent, {sub.connects_spent} Connects spent.</div>
        : <Empty>No draft is waiting for approval on this job (status: {d.status}). <Link to={`/jobs/${id}`}>Job detail</Link></Empty>}
    </div>;
  }
  const critiques = p?.critiques ?? [];
  const comp = p?.compliance;
  const paragraphs = text.split("\n\n");
  const unsupported = claims.filter((c) => c.status === "unsupported").length;

  return (
    <div className="page">
      <div className="row between wrap"><h1>Proposal studio</h1><Link to={`/jobs/${id}`}>Job detail</Link></div>
      <p className="muted">{p?.title}</p>
      {err && <ErrorBox error={err} />}
      {run ? (
        <div className="card">
          <h2>Running your decision</h2>
          <RunTimeline runId={run} onEnd={(st) => { setBusy(false); setRun(null); setResult(st ?? null); load(); }} />
        </div>
      ) : p && (
        <div className="studio">
          <section className="card">
            <h2>Draft</h2>
            <label htmlFor="draft" className="muted">Edit freely. Edits are diffed, learned as style, and re-checked by Compliance before you approve again.</label>
            <textarea id="draft" rows={14} value={text} onChange={(e) => setText(e.target.value)} onBlur={recheck} data-testid="draft-editor" />
            <div className="row wrap gap">
              {paragraphs.map((_, i) => <button key={i} className="small" disabled={busy} onClick={() => regenerate(i)}>Regenerate ¶{i + 1}</button>)}
            </div>
            <h3>Claims and evidence <span className="muted small">(hover or focus a claim)</span></h3>
            <p className="claims" data-testid="claims">{claims.map((c, i) => <EvidenceHover key={i} claim={c} />)}</p>
            {unsupported > 0 && <p className="warn-text">{unsupported} unsupported claim(s) will be removed by Compliance.</p>}
            {p.draft.screening_answers?.length ? <><h3>Screening answers</h3><ol>{p.draft.screening_answers.map((a: string, i: number) => <li key={i}>{a}</li>)}</ol></> : null}
          </section>
          <aside className="stack">
            <section className="card"><h2>Critic</h2>
              {critiques.length ? critiques.map((c: any, i: number) => (
                <div key={i}><Badge tone={c.passed ? "good" : "warn"}>round {c.revision + 1}: {c.passed ? "pass" : "revise"}</Badge>
                  {c.reasons.length ? <ul>{c.reasons.map((r: string, j: number) => <li key={j}>{r}</li>)}</ul> : null}</div>
              )) : <p className="muted">–</p>}
            </section>
            <section className="card"><h2>Compliance</h2>
              {comp ? (comp.allowed ? <Badge tone="good">allowed</Badge> : <Badge tone="bad">blocked: {comp.blocked_reason}</Badge>) : null}
              {comp?.removed?.length ? <ul>{comp.removed.map((r: string, i: number) => <li key={i}>removed {r}</li>)}</ul> : <p className="muted">Nothing removed.</p>}
            </section>
            <section className="card"><h2>Risk and price</h2>
              <p>{p.risk.explanation}</p>
              <ul>{p.price.rationale.map((r: string, i: number) => <li key={i}>{r}</li>)}</ul>
            </section>
            <section className="card" data-testid="dry-run"><h2>Dry run: what will be sent</h2>
              <p>Bid <strong>${p.dry_run?.would_send?.bid_amount}</strong> · cost <strong>{p.dry_run?.connects_cost} Connects</strong></p>
              <details><summary>Exact payload</summary><pre className="post">{JSON.stringify(p.dry_run?.would_send, null, 1)}</pre></details>
            </section>
            <section className="card"><h2>Decision</h2>
              <ApprovalPanel busy={busy} edited={text} original={p.draft.cover_letter} cost={{ amount: p.price.amount, connects: p.dry_run?.connects_cost }} onDecide={decide} />
              {result && <p className="muted">Last result: {result}</p>}
            </section>
          </aside>
        </div>
      )}
    </div>
  );
}
