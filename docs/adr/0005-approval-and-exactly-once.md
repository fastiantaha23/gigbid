# ADR 0005: interrupt() approval and exactly-once execution
**Decision:** `approval` calls `interrupt(payload)`; `execute` runs only after `Command(resume=approve)`.
Idempotency keys derive from the thread (`sha256(tenant|job|thread|submit)`), GigSim honours them, and
`executed_actions` records completion. **Why:** a crash between "approved" and "submitted" replays `execute`,
and the marketplace returns the original result instead of submitting again (C6).
