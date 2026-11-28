import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { getJson, useSession } from "../lib/session";

export default function Onboarding() {
  const { token, setOnboarded, signIn, onboarded } = useSession();
  const nav = useNavigate();
  const [s, setS] = useState<any>(null);
  const [upload, setUpload] = useState({ title: "", text: "", skills: "" });
  const [upMsg, setUpMsg] = useState<string | null>(null);
  const [upworkToken, setUpworkToken] = useState("");
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => { getJson("/api/settings", token).then(setS).catch((e) => setErr(String(e))); }, [token]);
  if (!s) return <div className="center">{err ? <div className="state error">{err}</div> : "Loading…"}</div>;

  async function finish(e: React.FormEvent) {
    e.preventDefault();
    try {
      const body = { ...s, onboarded: true, saved_searches: String(s.saved_searches_text ?? s.saved_searches.join(", ")).split(",").map((x: string) => x.trim()).filter(Boolean) };
      delete body.saved_searches_text;
      await getJson("/api/settings", token, { method: "PUT", body: JSON.stringify(body) });
      if (upworkToken.trim()) await getJson("/api/auth/connect", token, { method: "POST", body: JSON.stringify({ provider: "upwork", access_token: upworkToken }) });
      signIn({ token, persona: body.persona, onboarded: true });
      setOnboarded();
      nav("/inbox");
    } catch (e) { setErr(String(e)); }
  }

  async function doUpload() {
    try {
      const r = await getJson("/api/portfolio/upload", token, { method: "POST", body: JSON.stringify({ title: upload.title, text: upload.text, kind: "case_study", skills: upload.skills.split(",").map((x) => x.trim()).filter(Boolean) }) });
      setUpMsg(`Indexed as ${r.id}`);
    } catch (e) { setUpMsg(String(e)); }
  }

  return (
    <div className="page narrow">
      <h1>Set up GigBid</h1>
      <form onSubmit={finish} className="stack" data-testid="onboarding-form">
        <fieldset className="card"><legend>1. Profile</legend>
          <label>Persona
            <select value={s.persona} onChange={(e) => setS({ ...s, persona: e.target.value })} data-testid="persona">
              <option value="ai_ml">AI/ML engineer</option><option value="fullstack">Full-stack web developer</option><option value="data_analyst">Data analyst</option>
            </select>
          </label>
        </fieldset>
        <fieldset className="card"><legend>2. Marketplace</legend>
          <label><input type="radio" name="mk" checked={s.marketplace === "gigsim"} onChange={() => setS({ ...s, marketplace: "gigsim" })} /> GigSim (simulator)</label>
          <label><input type="radio" name="mk" checked={s.marketplace === "upwork_live"} onChange={() => setS({ ...s, marketplace: "upwork_live" })} /> Upwork (official MCP server, OAuth)</label>
          {s.marketplace === "upwork_live" && <label>Upwork access token (stored encrypted)<input type="password" value={upworkToken} onChange={(e) => setUpworkToken(e.target.value)} /></label>}
        </fieldset>
        <fieldset className="card"><legend>3. Portfolio (optional upload)</legend>
          <label>Case study title<input value={upload.title} onChange={(e) => setUpload({ ...upload, title: e.target.value })} /></label>
          <label>Text (Markdown)<textarea rows={4} value={upload.text} onChange={(e) => setUpload({ ...upload, text: e.target.value })} /></label>
          <label>Skills (comma separated)<input value={upload.skills} onChange={(e) => setUpload({ ...upload, skills: e.target.value })} /></label>
          <button type="button" onClick={doUpload} disabled={upload.text.length < 20 || upload.title.length < 3}>Upload and index</button>
          {upMsg && <p className="muted">{upMsg}</p>}
        </fieldset>
        <fieldset className="card"><legend>4. Rates, filters and budget</legend>
          <div className="grid2">
            <label>Hourly rate (USD)<input type="number" min={1} value={s.hourly_rate} onChange={(e) => setS({ ...s, hourly_rate: +e.target.value })} /></label>
            <label>Minimum project budget<input type="number" min={0} value={s.min_budget} onChange={(e) => setS({ ...s, min_budget: +e.target.value })} /></label>
            <label>Weekly Connects budget<input type="number" min={0} value={s.weekly_connects_budget} onChange={(e) => setS({ ...s, weekly_connects_budget: +e.target.value })} data-testid="connects-budget" /></label>
            <label>Saved searches<input value={s.saved_searches_text ?? s.saved_searches.join(", ")} onChange={(e) => setS({ ...s, saved_searches_text: e.target.value })} data-testid="saved-searches" /></label>
          </div>
        </fieldset>
        {err && <div className="state error" role="alert">{err}</div>}
        <button className="primary" type="submit" data-testid="finish-onboarding">{onboarded ? "Save" : "Finish setup"}</button>
      </form>
    </div>
  );
}
