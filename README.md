# RelayGraph

**Chat with agents, automate tasks, and embed the same workflows in your own software.**

Build and run versioned multi-agent graphs, bring existing agent frameworks,
route among model providers, discover integrations, approve external effects,
and inspect recoverable execution from a local visual Studio.

RelayGraph v0.5 is a self-hosted developer release candidate. It is **not** yet a
production-certified distributed or multi-tenant service. The name and license
are provisional until the repository owner reviews them.

## Start in minutes

Python 3.11+; no API key or external dependency required for built-in offline
workflows.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
relaygraph-platform serve
```

Open **http://127.0.0.1:8765** and enter the printed local access token.
Choose **Try example notes** and **Send** for an offline walkthrough.
Use **Create agent** for model-backed conversation or **Tasks** for forms,
schedules, and workflow results. Open **Workflow studio** for graph editing.
See the [application and channel guide](docs/application.md) for Slack,
Telegram, scoped web access, MCP, SDK and CLI instructions.

The v0.5 release adds reviewed durable goals, model-generated plan and workflow
drafts, opt-in personal memory, signed declarative skills, artifact downloads,
a host-managed encrypted credential vault, native Discord/WhatsApp adapters,
and optional isolated Python/browser workers. See the
[personal platform guide](docs/personal-platform.md) and
[competitive coverage matrix](docs/competitive-coverage.md).

The Studio supports node creation, removal, dependencies, conditions, JSON
configurations, live run history, approvals, schedules and integration search.
A workflow version is immutable after its first save or execution; use the JSON
editor to increment the version when changing a saved workflow.

## Integration quickstart

Set RELAYGRAPH_API_TOKEN in the client shell to the token printed by the server.

```bash
relaygraph-client init
```

Use the Python SDK, dependency-free JavaScript/TypeScript package, CLI,
OpenAPI discovery at `/openapi.json`, or MCP stdio tools. Configure scoped
agent tokens and signed webhooks to trigger registered workflows without
giving integrations permission to edit workflows or approve writes.
See the [agent quickstart](docs/agent-quickstart.md) for end-to-end examples
and the portable agent skill.

## Architecture

```mermaid
flowchart TB
  UI[Studio / CLI / HTTP API / SDKs / signed events] --> CP[Control plane]
  MCP[MCP client] --> CP
  CP --> Q[(Versioned workflows / durable task queue)]
  Q --> W1[Worker A]
  Q --> W2[Worker B]
  W1 --> POLICY[Operator policy / approvals]
  W2 --> POLICY
  POLICY --> MODELS[Model routing]
  POLICY --> TOOLS[Connector SDK / OpenAPI import]
  POLICY --> AGENTS[Framework adapters / A2A / MCP]
  W1 --> TRACE[(Events / memory)]
  W2 --> TRACE
  TRACE --> OBS[Run inspection / Prometheus / OTLP export]
```

### Working capabilities

| Layer | Implementation |
|---|---|
| Runtime | Async task workers, DAG routing, joins, retries, bounded task timeouts |
| Durability | SQLite transactional queue, version digests, exclusive claims, expiring leases and fencing |
| Governance | Operator allowlist, scoped agent credentials, write approval, uncertain writes stop for human attention |
| Intelligence | Structured model output, bounded tool calls, ordered/cost/latency route policies, deterministic verification |
| Memory | Run-scoped lexical/vector retrieval plus opt-in token-scoped personal memory with explicit remember/forget |
| Application | Chat, reviewed goals and recurring plans, model-assisted drafts, signed workflow library, local tasks and downloadable artifacts |
| Execution isolation | Optional digest-pinned no-network container runner, reviewed remote browser actions with dedicated egress proxy, pinned HTTPS research |
| Channels | Slack, Telegram, Discord and WhatsApp private-message adapters; configured Slack/Telegram/Discord groups |
| Integrations | 72 fixed REST operations, 28 services, 13 provider adapters, 5 framework bridges, 8 optional SDK operations |
| Extensibility | Python and JS/TS SDKs, function tools, trusted plugins, JSON manifests, OpenAPI, MCP and A2A clients |
| Control plane | Token-protected HTTP API, scoped agents, signed triggers, recurring schedules, safe cancellation |
| Observability | Persistent execution events, Prometheus endpoint, metadata-only OTLP HTTP export |
| Evaluation | Deterministic assertion suites; synthetic fan-out benchmark |
| Deployment | Dockerfile, two-process Compose example, single-pod Kubernetes manifest |

Counts refer to declared executable operation definitions, not verified live
integrations. The test suite exercises REST wire contracts against fixtures;
optional SDKs and live third-party credentials are not included.

## Connect your tools

All external connector operations are disabled by default. Configure credentials
and explicitly allow exact operation IDs. Example:

```bash
export GITHUB_TOKEN="YOUR_TOKEN"
export RELAYGRAPH_ALLOWED_OPERATIONS="github.issues,github.create_issue"
relaygraph-platform serve
```

Use the **Integrations** view to add an operation to the workflow graph.
A read operation runs directly when dependencies are satisfied; a write
operation always waits for approval. Tool-using agents may call **read-only**
allowed operations only. Put writes in separate governed connector nodes.

Provider keys are likewise supplied through environment variables. Providers
use the remote API only if a workflow specifies them. Configure a real model
ID available in your account. See `examples/workflows/verified_agent.json`
and `examples/workflows/github_triage.json` (replace placeholder model IDs).

To use optional SDK bridges:

```bash
python -m pip install -e '.[aws,data,telegram,temporal]'
export RELAYGRAPH_SDK_ADAPTERS="aws.s3_list,redis.get"
```

SDK bridges appear in the integration API and run through a `framework` node.
Treat SQL/Cypher and externally submitted workflows as potentially mutating.
Only enable trusted SDK adapters using scoped credentials.

## Run API

Set a strong token explicitly before starting multiple processes:

```bash
export RELAYGRAPH_API_TOKEN="replace-with-a-strong-random-token"
relaygraph-platform --db ./platform.sqlite serve --workers 0
# Second terminal: same DB path, policy and connector configuration
relaygraph-platform --db ./platform.sqlite worker --concurrency 4
```

See [API and SDK](docs/platform-api.md), [integrations](docs/integrations.md),
[architecture](docs/platform-architecture.md), [validation](docs/validation.md)
and [security](SECURITY.md).

## Tests

```bash
python -m unittest discover -s tests -v
python benchmarks/fanout.py
node --check src/relaygraph/platform/web/app.js
```

Optional browser smoke:

```bash
python -m pip install playwright
python -m playwright install chromium
RELAYGRAPH_BROWSER_TEST=1 python -m unittest discover -s tests -p test_browser.py -v
```

CI runs the backend suite on Python 3.11, 3.12 and 3.13; its Chromium job
installs the browser. CI has not run on GitHub until the repository is pushed.

The original compact Python DAG API remains available; see
[core runtime](docs/core-runtime.md).

## Deployment limitations

Do not expose the server directly to the internet. The default is loopback
and a random local token. Remote use needs TLS, authentication at the reverse
proxy, network restrictions, secret management and backups. The administrator API
token grants administrator-level access to all workflows, schedules, inputs
and outputs. Scoped agent credentials restrict workflow versions and access to their own submitted runs. No general tenant isolation is implemented. An optional encrypted vault protects only configured credential values, not chat/job storage. Never put sensitive secrets
in workflow JSON, model prompts or outputs.

SQLite supports multiple worker processes on the **same machine and local
filesystem**. Kubernetes deployment is one pod; no shared network-filesystem
cluster or high-availability guarantee. External operations cannot provide
exactly-once semantics universally. Uncertain writes are not automatically
replayed. If a task is in attention state, inspect the external system manually.

## Status

This release implements a broad control-plane foundation with offline end-to-end
tests. It does not claim exhaustive vendor support, live integration tests,
arbitrary dynamic replanning, a hosted plugin marketplace, learned cost-quality
optimization, OAuth refresh flows, full MCP/A2A compliance, or enterprise
security. See the explicit [competitive coverage](docs/competitive-coverage.md),
[release qualification](docs/release-v0.5.md) and remaining gates in
`docs/validation.md`. Contributions welcome.
