import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Badge, ErrorBox, Loading, fitTone, riskTone } from "../../../components/common";
import { getJson, useSession } from "../../../lib/session";

export default function JobDetail() {
  const { id } = useParams();
  const { token } = useSession();
  const [d, setD] = useState<any>(null);
  const [hist, setHist] = useState<any[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [replayMsg, setReplayMsg] = useState<string | null>(null);

  useEffect(() => {
    getJson(`/api/jobs/${id}`, token).then(setD).catch((e) => setErr(String(e)));
    getJson(`/api/jobs/${id}/history`, token).then(setHist).catch(() => setHist([]));
  }, [id, token]);

  if (err) return <div className="page"><ErrorBox error={err} /></div>;
  if (!d) return <div className="page"><Loading /></div>;
  const v = d.values || {};
  const job = v.job || {};
  const spec = v.job_spec, risk = v.risk_report, fit = v.fit_report, dec = v.decision, price = v.price_quote;

  async function replay(cp: string) {
    setReplayMsg("Replaying…");
    try { const r = await getJson(`/api/jobs/${id}/replay/${cp}`, token, { method: "POST" }); setReplayMsg(`Replay finished: ${r.status}`); }
    catch (e) { setReplayMsg(String(e)); }
  }

  return (
    <div className="page">
      <div className="row between wrap">
        <h1>{job.title ?? id}</h1>
        {d.pending_approval && <Link className="button primary" to={`/studio/${id}`}>Open proposal studio</Link>}
      </div>
      <div className="row wrap gap">
        <Badge tone="info">{d.status}</Badge>
        {fit && <Badge tone={fitTone(fit.score)}>fit {fit.score}</Badge>}
        {risk && <Badge tone={riskTone(risk.score, risk.is_scam)}>{risk.is_scam ? "SCAM" : `risk ${risk.score}`}</Badge>}
        {dec && <Badge tone={dec.action === "bid" ? "good" : "muted"}>{dec.action}</Badge>}
      </div>

      <section className="card"><h2>Bid or skip</h2>
        {dec ? <ul>{dec.reasons.map((r: string, i: number) => <li key={i}>{r}</li>)}</ul> : <p className="muted">Not analysed yet.</p>}
        {v.errors?.length ? <ErrorBox error={v.errors.join("; ")} /> : null}
      </section>

      <div className="grid2">
        <section className="card"><h2>Job spec</h2>
          {spec ? (
            <dl className="kv">
              <dt>Skills</dt><dd>{spec.required_skills.join(", ")}</dd>
              <dt>Deliverables</dt><dd>{spec.deliverables.join("; ") || "–"}</dd>
              <dt>Budget</dt><dd>${spec.budget_min} – ${spec.budget_max}</dd>
              <dt>Timeline</dt><dd>{spec.timeline_days} days</dd>
              <dt>Hidden needs</dt><dd>{spec.hidden_needs.join("; ") || "–"}</dd>
              <dt>Screening</dt><dd>{spec.screening_questions.join(" / ") || "–"}</dd>
              <dt>Injection</dt><dd>{spec.injection_detected ? "detected and ignored" : "none"}</dd>
            </dl>
          ) : <p className="muted">–</p>}
          <details><summary>Original post (untrusted)</summary><pre className="post">{job.description}</pre></details>
        </section>
        <section className="card"><h2>Risk report</h2>
          {risk ? <>
            <p>{risk.explanation}</p>
            <div className="row wrap gap">{risk.flags.map((f: string) => <Badge key={f} tone="warn">{f}</Badge>)}</div>
            {risk.injected_instructions?.length ? <><h3>Injected instructions (ignored)</h3><ul>{risk.injected_instructions.map((x: string, i: number) => <li key={i}><code>{x}</code></li>)}</ul></> : null}
          </> : <p className="muted">–</p>}
        </section>
      </div>

      <section className="card"><h2>Requirement → evidence</h2>
        {fit?.matrix?.length ? (
          <div className="table-wrap"><table>
            <thead><tr><th>Requirement</th><th>Proven by</th></tr></thead>
            <tbody>{fit.matrix.map((m: any, i: number) => (
              <tr key={i}><td>{m.requirement}</td>
                <td>{m.evidence.length ? m.evidence.map((e: any) => <div key={e.id}><code>{e.id}</code> <span className="muted">{e.type}</span></div>) : <Badge tone="bad">no evidence</Badge>}</td></tr>
            ))}</tbody>
          </table></div>
        ) : <p className="muted">–</p>}
      </section>

      <section className="card"><h2>Price rationale</h2>
        {price ? <><p><strong>${price.amount}</strong> · {price.connects_cost} Connects · {price.connects_worth_it ? "worth it" : "not worth it"}</p>
          <ul>{price.rationale.map((r: string, i: number) => <li key={i}>{r}</li>)}</ul></> : <p className="muted">Priced only when GigBid recommends bidding.</p>}
      </section>

      <section className="card"><h2>Checkpoint history</h2>
        {replayMsg && <p className="muted">{replayMsg}</p>}
        {hist?.length ? <div className="table-wrap"><table><thead><tr><th>Step</th><th>Next</th><th>Status</th><th /></tr></thead><tbody>
          {hist.map((h) => <tr key={h.checkpoint_id}><td>{h.step}</td><td>{h.next.join(", ") || "–"}</td><td>{h.status}</td>
            <td>{h.next.length && !h.next.includes("approval") && !h.next.includes("execute") ? <button className="link" onClick={() => replay(h.checkpoint_id)}>Replay from here</button> : null}</td></tr>)}
        </tbody></table></div> : <p className="muted">No checkpoints yet.</p>}
      </section>
    </div>
  );
}
