import { useState } from "react";

export type ApprovalAction = { action: "approve" | "edit" | "reject"; edited_text?: string; reason?: string; slot?: string };

/** Approve / edit / reject. Reject requires a reason; edit sends the edited text back through Compliance. */
export function ApprovalPanel({ busy, edited, original, onDecide, cost }: {
  busy: boolean; edited: string; original: string; cost?: { amount?: number; connects?: number };
  onDecide: (a: ApprovalAction) => void;
}) {
  const [reason, setReason] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const changed = edited.trim() !== original.trim();
  return (
    <div className="approval" aria-label="Approval">
      {cost && <p className="muted">Approving submits this proposal for <strong>${cost.amount}</strong> and spends <strong>{cost.connects} Connects</strong>.</p>}
      <div className="row">
        {changed ? (
          <button className="primary" disabled={busy} onClick={() => onDecide({ action: "edit", edited_text: edited })} data-testid="save-edit">
            Save edit and re-check
          </button>
        ) : (
          <button className="primary" disabled={busy} onClick={() => onDecide({ action: "approve" })} data-testid="approve">Approve and submit</button>
        )}
        <button disabled={busy} onClick={() => setRejecting(!rejecting)} data-testid="reject-open">Reject…</button>
      </div>
      {rejecting && (
        <form className="row" onSubmit={(e) => { e.preventDefault(); if (reason.trim()) onDecide({ action: "reject", reason }); }}>
          <label className="grow">Reason<input value={reason} onChange={(e) => setReason(e.target.value)} required placeholder="e.g. client budget too low" data-testid="reject-reason" /></label>
          <button type="submit" disabled={busy || !reason.trim()} data-testid="reject-confirm">Confirm reject</button>
        </form>
      )}
    </div>
  );
}
