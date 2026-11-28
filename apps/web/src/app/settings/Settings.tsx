import { useEffect, useState } from "react";
import { ErrorBox, Loading } from "../../components/common";
import { getJson, useSession } from "../../lib/session";

export default function Settings() {
  const { token } = useSession();
  const [s, setS] = useState<any>(null);
  const [me, setMe] = useState<any>(null);
  const [mem, setMem] = useState<any>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = () => {
    getJson("/api/settings", token).then((x) => setS({ ...x, searches: x.saved_searches.join(", ") })).catch((e) => setErr(String(e)));
    getJson("/api/auth/me", token).then(setMe).catch(() => {});
    getJson("/api/memory", token).then(setMem).catch(() => {});
  };
  useEffect(load, [token]);
  if (err) return <div className="page"><ErrorBox error={err} /></div>;
  if (!s) return <div className="page"><Loading /></div>;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const body = { ...s, saved_searches: s.searches.split(",").map((x: string) => x.trim()).filter(Boolean) };
    delete body.searches;
    try { await getJson("/api/settings", token, { method: "PUT", body: JSON.stringify(body) }); setMsg("Saved."); } catch (e) { setMsg(String(e)); }
  }
  async function forget(kind: string, key: string) {
    await getJson(`/api/memory/${kind}/${encodeURIComponent(key)}`, token, { method: "DELETE" });
    getJson("/api/memory", token).then(setMem);
  }

  return (
    <div className="page narrow">
      <h1>Settings</h1>
      <form className="card stack" onSubmit={save}>
        <label>Autonomy
          <select value={s.autonomy} onChange={(e) => setS({ ...s, autonomy: e.target.value })} data-testid="autonomy">
            <option value="suggest">Suggest only (I decide everything)</option>
            <option value="auto_skip_low_fit">Auto-skip low-fit jobs (never auto-send)</option>
          </select>
        </label>
        <div className="grid2">
          <label>Weekly Connects budget<input type="number" value={s.weekly_connects_budget} onChange={(e) => setS({ ...s, weekly_connects_budget: +e.target.value })} /></label>
          <label>Minimum budget<input type="number" value={s.min_budget} onChange={(e) => setS({ ...s, min_budget: +e.target.value })} /></label>
          <label>Hourly rate<input type="number" value={s.hourly_rate} onChange={(e) => setS({ ...s, hourly_rate: +e.target.value })} /></label>
          <label>Jobs per search<input type="number" value={s.scout_limit} onChange={(e) => setS({ ...s, scout_limit: +e.target.value })} /></label>
        </div>
        <label>Saved searches (comma separated)<input value={s.searches} onChange={(e) => setS({ ...s, searches: e.target.value })} /></label>
        <label className="check"><input type="checkbox" checked={s.scouting_enabled} onChange={(e) => setS({ ...s, scouting_enabled: e.target.checked })} /> Scheduled scouting on</label>
        <button className="primary" type="submit">Save settings</button>
        {msg && <p className="muted" role="status">{msg}</p>}
      </form>
      <section className="card"><h2>Connected accounts</h2>
        <p>Marketplace: <strong>{s.marketplace}</strong>. Connected OAuth providers: {me?.connected?.length ? me.connected.join(", ") : "none"} (tokens stored encrypted, never shown).</p>
      </section>
      <section className="card" data-testid="memory"><h2>What GigBid has learned</h2>
        {!mem ? <Loading /> : <>
          <h3>Style memory <span className="muted small">(promoted after the same edit in 3+ drafts)</span></h3>
          {mem.style.length ? <ul>{mem.style.map((m: any) => <li key={m.key}><code>{m.rule}</code> <button className="link" onClick={() => forget("style", m.key)}>Forget</button></li>)}</ul> : <p className="muted">Nothing promoted yet ({mem.observations.edits} edits observed).</p>}
          <h3>Outcome memory <span className="muted small">(categories with 5+ proposals, +15 pt reply lift)</span></h3>
          {mem.outcome.length ? <ul>{mem.outcome.map((m: any) => <li key={m.key}>{m.category}: {m.hint} ({(100 * m.reply_rate).toFixed(0)}% vs {(100 * m.category_mean).toFixed(0)}%) <button className="link" onClick={() => forget("outcome", m.key)}>Forget</button></li>)}</ul> : <p className="muted">Nothing promoted yet ({mem.observations.outcomes} outcomes observed).</p>}
        </>}
      </section>
    </div>
  );
}
