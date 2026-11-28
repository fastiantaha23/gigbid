import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { ErrorBox, Loading } from "../../../components/common";
import { RunTimeline } from "../../../components/RunTimeline";
import { getJson, useSession } from "../../../lib/session";

/** Live run timeline plus the full trace: every node and MCP tool span with tokens, cost and masked args. */
export default function RunDetail() {
  const { id } = useParams();
  const { token } = useSession();
  const [run, setRun] = useState<any>(null);
  const [trace, setTrace] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = async () => {
    try {
      const r = await getJson(`/api/runs/${id}`, token);
      setRun(r);
      setTrace(await getJson(`/api/traces/${r.trace_id}`, token));
    } catch (e) { setErr(String(e)); }
  };
  useEffect(() => { load(); }, [id, token]);
  if (err) return <div className="page"><ErrorBox error={err} /></div>;
  if (!run) return <div className="page"><Loading /></div>;
  const t0 = trace?.spans?.[0]?.start ?? 0;
  return (
    <div className="page">
      <h1>Run {id}</h1>
      <p className="muted">{run.thread_id} · {run.kind} · {run.status} · trace <code>{run.trace_id}</code></p>
      <section className="card"><h2>Progress</h2><RunTimeline runId={id!} onEnd={load} /></section>
      <section className="card"><h2>Trace</h2>
        {!trace ? <Loading /> : <>
          <p>{trace.spans.length} spans · {trace.duration_s}s · {trace.tokens} tokens · ${trace.usd}</p>
          <div className="table-wrap"><table>
            <thead><tr><th>Start</th><th>Span</th><th>Kind</th><th>ms</th><th>Tokens in/out</th><th>Model</th><th>Attributes (PII-masked)</th></tr></thead>
            <tbody>{trace.spans.map((s: any) => (
              <tr key={s.span_id} className={s.kind === "tool" ? "tool-row" : ""}>
                <td>+{(s.start - t0).toFixed(2)}s</td><td>{s.name}</td><td>{s.kind}</td><td>{((s.end - s.start) * 1000).toFixed(0)}</td>
                <td>{s.tokens_in}/{s.tokens_out}</td><td className="small">{s.model ?? ""}</td>
                <td className="small"><code>{JSON.stringify(s.attrs).slice(0, 160)}</code></td>
              </tr>
            ))}</tbody>
          </table></div>
        </>}
      </section>
    </div>
  );
}
