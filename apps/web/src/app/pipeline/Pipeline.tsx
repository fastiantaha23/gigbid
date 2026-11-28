import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ErrorBox, Loading } from "../../components/common";
import { getJson, useSession } from "../../lib/session";

export default function Pipeline() {
  const { token } = useSession();
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const load = () => getJson("/api/proposals/pipeline", token).then(setD).catch((e) => setErr(String(e)));
  useEffect(() => { load(); const id = setInterval(load, 8000); return () => clearInterval(id); }, [token]);
  async function sync() {
    setSyncing(true);
    try { await getJson("/api/messages/sync", token, { method: "POST" }); await load(); } catch (e) { setErr(String(e)); }
    setSyncing(false);
  }
  return (
    <div className="page">
      <div className="row between wrap"><h1>Pipeline</h1><button onClick={sync} disabled={syncing}>{syncing ? "Syncing…" : "Sync marketplace events"}</button></div>
      {err && <ErrorBox error={err} />}
      {!d ? <Loading /> : (
        <div className="kanban" data-testid="kanban">
          {d.stages.map((s: string) => (
            <section key={s} className="col" aria-label={s}>
              <h2>{s} <span className="muted">{d.board[s].length}</span></h2>
              {d.board[s].map((c: any) => (
                <Link key={c.job_id + s} to={s === "drafted" ? `/studio/${c.job_id}` : `/jobs/${c.job_id}`} className="kcard">
                  <strong>{c.title}</strong><span className="muted small">{c.category}</span>
                  <span className="small">${c.price}{c.connects != null ? ` · ${c.connects} Connects` : ""}</span>
                </Link>
              ))}
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
