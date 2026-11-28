import { useEffect, useState } from "react";
import { Empty, ErrorBox, Loading } from "../../components/common";
import { getJson, useSession } from "../../lib/session";

function Bar({ value, max }: { value: number; max: number }) {
  return <span className="bar" aria-hidden><span style={{ width: `${max ? (100 * value) / max : 0}%` }} /></span>;
}

export default function Analytics() {
  const { token } = useSession();
  const [a, setA] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { getJson("/api/analytics", token).then(setA).catch((e) => setErr(String(e))); }, [token]);
  if (err) return <div className="page"><ErrorBox error={err} /></div>;
  if (!a) return <div className="page"><Loading /></div>;
  const t = a.totals;
  return (
    <div className="page">
      <h1>Analytics</h1>
      <div className="tiles">
        <div className="tile"><span className="muted">Submitted</span><strong>{t.submitted}</strong></div>
        <div className="tile"><span className="muted">Reply rate</span><strong>{t.submitted ? ((100 * t.replied) / t.submitted).toFixed(0) : 0}%</strong></div>
        <div className="tile"><span className="muted">Hire rate</span><strong>{t.submitted ? ((100 * t.hired) / t.submitted).toFixed(0) : 0}%</strong></div>
        <div className="tile"><span className="muted">Connects spent</span><strong>{t.connects_spent}</strong></div>
        <div className="tile"><span className="muted">p95 job analysed</span><strong>{a.latency.job_analysed_p95_s ?? "–"}s</strong><span className="small muted">budget {a.budgets?.job_analysed}s</span></div>
        <div className="tile"><span className="muted">Cost</span><strong>${a.cost.usd_total}</strong><span className="small muted">{a.cost.tokens_per_job} tok/run</span></div>
      </div>
      <section className="card"><h2>Reply and hire rate by category</h2>
        {a.by_category.length ? <div className="table-wrap"><table><thead><tr><th>Category</th><th>Submitted</th><th>Reply rate</th><th /><th>Hire rate</th><th>Connects</th></tr></thead>
          <tbody>{a.by_category.map((c: any) => <tr key={c.category}><td>{c.category}</td><td>{c.submitted}</td><td>{(100 * c.reply_rate).toFixed(0)}%</td><td><Bar value={c.reply_rate} max={1} /></td><td>{(100 * c.hire_rate).toFixed(0)}%</td><td>{c.connects}</td></tr>)}</tbody></table></div>
          : <Empty>No submitted proposals yet.</Empty>}
      </section>
      <div className="grid2">
        <section className="card"><h2>Top rejection reasons</h2>{a.top_rejection_reasons.length ? <ul>{a.top_rejection_reasons.map(([r, n]: any) => <li key={r}>{r} ({n})</li>)}</ul> : <p className="muted">None yet.</p>}</section>
        <section className="card"><h2>Top skip reasons</h2>{a.top_skip_reasons.length ? <ul>{a.top_skip_reasons.map(([r, n]: any) => <li key={r}>{r} ({n})</li>)}</ul> : <p className="muted">None yet.</p>}</section>
      </div>
    </div>
  );
}
