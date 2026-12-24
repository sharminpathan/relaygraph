# Control-plane design

The original Python API and new declarative platform coexist. The latter is
the recommended local control plane.

## State machine

When a workflow is registered, its canonical topological order and content
hash define an immutable name/version. A run copies that definition and
persists every task. A worker transaction refreshes dependencies, evaluates pure
conditions, transitions gated tasks to approval, then exclusively claims one
ready task using a random fencing token. It heartbeats while executing.
Completion must present that unexpired token. A stale worker cannot commit.
Terminal node results are durable in the same transaction as their event.

Expired read tasks can retry if their attempt budget permits. Expired write
tasks transition to attention. A connector's declared effect is pinned with the
task; execution checks it again against current policy before calling. An
uncertain write or timeout stops the run for inspection. No background replay
of write work. A task may finish externally even after its local lease expires.

SQLite's transaction protects claims and completion, not network effect delivery.
Read retries may duplicate harmless queries or consume another model call.
Cancellation is refused while tasks are active. Schedule ticks are coalesced,
and invalid schedules are disabled if their integration policy changes.

## Models and validation

Provider routes use operator-supplied price or latency estimates to rank
candidates; fallback occurs only on transient connector failures. Total token
usage is provider-reported; post-call ceilings do not cap actual billed tokens.
A formatted model answer can be parsed as JSON and checked against a limited
schema, then verified against deterministic predicates or an independent agent.
A self-reported confidence score is not a calibrated probability. No learned
router or arbitrary autonomous graph expansion is implied.

## Storage and security

DB, tasks, event logs, and run-scoped memories use JSON. Embeddings may be stored
with content; cosine scores compare vectors of equal dimension. Use a consistent
embedding model and dimension per scope. Retrieval falls back to lexical
matching where a vector is absent or different size. This is small-scale local
memory, not a managed vector index.

Studio is a same-origin static client, with credentials in memory only. One
administrator token protects JSON endpoints. Connector credentials are read from
environment variables, not request body. HTTP requests use operator-known bases,
escaped path segments, no redirects or proxy, and bounded JSON responses.
Operator-supplied hosts can still reach internal networks: never load untrusted
manifests. Enterprise deployments require outbound firewall policy, encryption,
SSO/OAuth, scoped role permissions, tenant separation and external review.

The scheduler uses interval seconds and coalesces missed ticks. The Prometheus
endpoint exposes state counts; OTLP export is explicit and metadata-only.
