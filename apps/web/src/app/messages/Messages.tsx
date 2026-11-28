import { useEffect, useState } from "react";
import { Badge, Empty, ErrorBox, Loading } from "../../components/common";
import { RunTimeline } from "../../components/RunTimeline";
import { getJson, useSession } from "../../lib/session";

export default function Messages() {
  const { token } = useSession();
  const [threads, setThreads] = useState<any[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [run, setRun] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const load = () => getJson("/api/messages", token).then((t) => { setThreads(t); setErr(null); }).catch((e) => setErr(String(e)));
  useEffect(() => { load(); }, [token]);

  async function sync() {
    setSyncing(true);
    try { await getJson("/api/messages/sync", token, { method: "POST" }); await load(); } catch (e) { setErr(String(e)); }
    setSyncing(false);
  }
  async function decide(cid: string, action: "approve" | "edit" | "reject", original: string, slot?: string) {
    const edited = drafts[cid];
    const body = action === "reject" ? { action, reason: "not now" } : edited && edited !== original ? { action: "edit", edited_text: edited, slot } : { action: "approve", slot };
    try { const r = await getJson(`/api/approvals/message/${cid}`, token, { method: "POST", body: JSON.stringify(body) }); setRun(r.run_id); } catch (e) { setErr(String(e)); }
  }

  return (
    <div className="page">
      <div className="row between wrap"><h1>Messages</h1><button onClick={sync} disabled={syncing}>{syncing ? "Checking…" : "Check for client replies"}</button></div>
      {err && <ErrorBox error={err} />}
      {run && <div className="card"><RunTimeline runId={run} compact onEnd={() => { setRun(null); load(); }} /></div>}
      {!threads ? <Loading /> : threads.length === 0 ? <Empty>No client conversations yet. Replies appear after proposals are submitted.</Empty> : threads.map((t) => (
        <section key={t.conversation_id} className="card" data-testid="thread">
          <div className="row between wrap"><h2>{t.job_id}</h2><div className="row gap">{t.intent && <Badge tone={t.intent.intent === "scam_signal" ? "bad" : "info"}>{t.intent.intent}</Badge>}<span className="muted">{t.status}</span></div></div>
          <ol className="thread">{t.messages.map((m: any, i: number) => <li key={i} className={`msg msg-${m.from}`}><span className="muted small">{m.from}</span> {m.text}</li>)}</ol>
          {t.intent?.injected_instructions?.length ? <p className="warn-text">Injected instructions in the client message were ignored.</p> : null}
          {t.suggested && t.status === "awaiting_approval" && (
            <div className="stack">
              <label>Suggested reply<textarea rows={4} value={drafts[t.conversation_id] ?? t.suggested.text} onChange={(e) => setDrafts({ ...drafts, [t.conversation_id]: e.target.value })} /></label>
              {t.suggested.slots?.length ? <p className="muted">Interview slots offered: {t.suggested.slots.join(", ")}</p> : null}
              <div className="row gap">
                <button className="primary" onClick={() => decide(t.conversation_id, "approve", t.suggested.text, t.suggested.slots?.[0])}>Approve and send</button>
                <button onClick={() => decide(t.conversation_id, "reject", t.suggested.text)}>Reject</button>
              </div>
            </div>
          )}
        </section>
      ))}
    </div>
  );
}
