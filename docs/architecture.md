# Runtime design

The graph is immutable by convention. A runner accepts an input JSON object.
Every runnable node receives its own copy of the last committed input and output
snapshot. Nodes return JSON instead of mutating shared state. Each scheduling
wave completes before a subsequent wave is scheduled.

Dependency states: waiting, done, skipped, failed. Default joins require all
dependencies to complete successfully. Explicit predicates may implement
alternative joins after all predecessors are done or skipped. Failed ancestors
block dependents; independent branches can finish.

Node attempts are append-only events. Final node outcomes and the run revision
are atomically committed after each wave. A paused approval stores a prompt and
requires an explicit boolean decision. Denial skips the node. Successful nodes
are never replayed during normal resume. A failed node may be reset with
`retry_failed=True`. For process crashes, retry the unfinished wave only after
ensuring the previous process has exited. External side effects are not rolled back.

The model protocol receives messages and tool definitions, and returns a reply
with tool calls and optional usage counters. The agent validates allowlists and
tool arguments. It processes calls sequentially to avoid implicit concurrency
among side-effecting tools. Orchestrate independent agents with graph nodes.
Model usage counters are provider-reported, so unknown usage cannot be enforced
as a hard cost limit.

## Research roadmap

1. Distributed leases, heartbeats and an outbox for effect delivery.
2. Versioned workflow specifications and durable dynamic graph expansion.
3. Provider contracts, streamed tokens, and explicit input/output access controls.
4. Pluggable semantic memory, retrieval evaluation, and context compaction.
5. Live trace explorer and a small authenticated API.
6. Public task corpus, model/provider matrix and fair external baselines.

These items are not implemented in v0.1.
