# RelayGraph

**Make agent workflows inspectable, interruptible, and restartable.**

A compact, model-agnostic Python runtime with explicit execution contracts.
Orchestrate tool-using agents in parallel, route work based on evidence, pause for human
review, and inspect exactly what happened. Run the complete offline demo without
an API key or any runtime dependencies.

> v0.1.0 · Early release. The name is provisional; availability has not been checked.

## Quick start

Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
relaygraph demo
```

Copy the printed run ID. Approve the proposed release and export its trace:

```bash
relaygraph decide YOUR_RUN_ID approve
relaygraph report YOUR_RUN_ID --output trace.html
```

Open `trace.html` in a browser. All commands use the same local SQLite database
by default. Use `relaygraph --db path/to/file.sqlite demo` to choose another.

## Why this exists

An LLM generating a sensible answer is not the same thing as a reliable system.
RelayGraph separates model decisions from execution policy.

| Layer | Contract |
|---|---|
| Graph | Validate dependencies, branch, join, parallelize |
| Runner | Bounded concurrency, explicit retries/timeouts, checkpoint/resume |
| Agent | Model-agnostic tool loop with allowlists and bounded turns/calls |
| Memory | JSON key/value persistence and scoped lexical search |
| Approval | Persisted human decisions before a gated node executes |
| MCP | Minimal stdio tool discovery and invocation |
| Trace | Transactional wave checkpoints, attempt events, offline HTML inspection |
| Evaluation | Deterministic checks, elapsed time, pass rate |

```mermaid
flowchart LR
    I[Inputs] --> A[Agent A]
    I --> B[Agent B]
    A --> C[Evidence review]
    B --> C
    C --> D{Risk?}
    D -->|Yes| E[Mitigation plan]
    D -->|No| F[Standard plan]
    E --> G[Human approval]
    F --> G
    G --> H[Execute]
    C -.-> S[(SQLite state and events)]
    G -.-> S
```

## A workflow in 15 lines

```python
import asyncio
from relaygraph import Graph, Node, Runner, Store, Approval

async def research(ctx):
    return {"evidence": ctx.inputs["question"]}

async def review(ctx):
    return {"reviewed": ctx.outputs["research"]["evidence"]}

async def main():
    graph = Graph(Node("research", research),
                  Node("review", review, ("research",), approval=Approval("Proceed?")))
    with Store("workflow.sqlite") as store:
        runner = Runner(graph, store)
        result = await runner.run({"question": "Check availability"})
        print(result.pending)
        result = await runner.resume(result.run_id, {"review": True})
        print(result.outputs)

asyncio.run(main())
```

For multiple tool-using agents and a verification stage, run:

```bash
python examples/multi_agent.py
```

This example uses a deterministic scripted model, not an actual LLM. For an
optional live model example, set `OPENAI_API_KEY` and `RELAYGRAPH_MODEL` (a model
available to your account), then run `python examples/model_agent.py`.
Live requests may incur charges. The adapter accepts compatible chat-completion
endpoints, and custom providers implement the small async `Model` protocol.

## Reproducibility

```bash
python -m unittest discover -s tests -v
python benchmarks/fanout.py
```

The fan-out benchmark compares the same synthetic asynchronous sleep workload
with concurrency 1 and 8. It measures scheduling and I/O overlap, not model
accuracy, token costs, or superiority over other agent frameworks.

## Operating boundaries

- Run one active executor per run ID. SQLite revision checks prevent stale
  checkpoint writes but are not a distributed worker lease.
- A crash may replay an unfinished wave. Side-effecting tools must use external
  idempotency keys (a stable `ctx.operation_id` is provided). No exactly-once guarantee.
- Nodes are static DAGs with runtime predicates, not arbitrary cyclic graphs.
  Use a bounded agent loop for iterative tool use.
- Predicates must be pure and synchronous. Bump `Graph(version=...)` whenever
  function behavior changes. Checkpoint signatures do not hash callable code.
- Only JSON-serializable values are persisted. Memory is scoped lexical search,
  not embeddings or a semantic vector store. Memory writes are separate from wave commits.
- Timeouts on async tasks are cooperative; blocking provider requests executed
  in a thread may continue until their own timeout. Reported token limits are checked
  after model calls, not a hard prebilling constraint.
- External model/provider behavior and third-party MCP servers are not validated
  by the offline test suite. The MCP client supports a limited stdio subset and
  JSON schemas use a limited set of keywords.
- Do not treat model outputs as authorization. Put every consequential operation
  behind explicit, trusted application policy and a human-approved graph node.
  Tools and MCP servers execute with the current process permissions; no sandbox
  is supplied.
- Local state and reports can contain sensitive inputs, errors and outputs. No
  authentication, encryption, secret redaction, deployment API or multi-tenant isolation.
- The HTML export is an offline trace report, not a live dashboard.

See [architecture](architecture.md), [security](../SECURITY.md) and
[contribution guide](../CONTRIBUTING.md). Apache-2.0 license included, subject to
repository owner's review before publication.
