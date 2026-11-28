import { useId, useState } from "react";

export type ClaimView = { text: string; status: string; evidence_ids: string[]; score?: number; evidence?: { id: string; title?: string; snippet?: string }[] };

const LABEL: Record<string, string> = { supported: "Supported", partly_supported: "Partly supported", unsupported: "Unsupported", non_factual: "Not a factual claim" };

/** A claim span; hover or focus shows the evidence behind it (keyboard accessible). */
export function EvidenceHover({ claim }: { claim: ClaimView }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const factual = claim.status !== "non_factual";
  return (
    <span className={`claim claim-${claim.status}`} tabIndex={factual ? 0 : -1} aria-describedby={factual ? id : undefined}
      onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)} onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}
      data-testid="claim">
      {claim.text}{" "}
      {factual && open && (
        <span role="tooltip" id={id} className="tip">
          <strong>{LABEL[claim.status] ?? claim.status}</strong>
          {claim.evidence && claim.evidence.length ? claim.evidence.map((e) => (
            <span key={e.id} className="tip-ev"><code>{e.id}</code> {e.title}<br /><span className="muted">{(e.snippet || "").slice(0, 220)}</span></span>
          )) : claim.evidence_ids.length ? claim.evidence_ids.map((i) => <code key={i}>{i}</code>) : <span>No evidence found - this claim will be removed.</span>}
        </span>
      )}
    </span>
  );
}
