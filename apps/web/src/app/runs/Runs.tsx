import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Empty, ErrorBox, Loading } from "../../components/common";
import { getJson, useSession } from "../../lib/session";

export default function Runs() {
  const { token } = useSession();
  const [runs, setRuns] = useState<any[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { getJson("/api/runs", token).then(setRuns).catch((e) => setErr(String(e))); }, [token]);
  return (
    <div className="page">
      <h1>Agent runs</h1>
      {err && <ErrorBox error={err} />}
      {!runs ? <Loading /> : runs.length === 0 ? <Empty>No runs yet.</Empty> : (
        <div className="table-wrap"><table>
          <thead><tr><th>Run</th><th>Thread</th><th>Kind</th><th>Status</th><th>Duration</th><th>Tokens</th></tr></thead>
          <tbody>{runs.map((r) => (
            <tr key={r.run_id}><td><Link to={`/runs/${r.run_id}`}>{r.run_id}</Link></td><td className="small">{r.thread_id}</td><td>{r.kind}</td><td>{r.status}</td>
              <td>{r.ended ? `${(r.ended - r.started).toFixed(1)}s` : "running"}</td><td>{r.tokens}</td></tr>
          ))}</tbody>
        </table></div>
      )}
    </div>
  );
}
