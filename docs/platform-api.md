# Platform API and plugin SDK

Start `relaygraph-platform serve`. All APIs except static assets and /health
require `Authorization: Bearer <RELAYGRAPH_API_TOKEN>`. Send JSON objects for
POST bodies. The server does not expose credential values.

| Method | Path | Body or response |
|---|---|---|
| GET | /api/templates | Offline template specs and inputs |
| GET | /api/workflows | Registered immutable workflow versions |
| POST | /api/workflows | {"workflow": {...}} |
| POST | /api/jobs | {"workflow": {...}, "inputs": {...}} or name/version |
| GET | /api/jobs | Recent runs |
| GET | /api/jobs/{id} | Run inputs, spec, tasks, states and outputs |
| GET | /api/jobs/{id}/events?after=0 | Incremental execution events |
| POST | /api/jobs/{id}/approve | {"node":"id","allow":true} |
| POST | /api/jobs/{id}/cancel | {} (no currently running tasks) |
| GET | /api/catalog | Connector, provider and loaded SDK/agent adapter metadata |
| GET | /api/schedules | Interval schedules |
| POST | /api/schedules | {"name":"workflow","version":"1","inputs":{},"interval":3600} |
| POST | /api/schedules/{id}/disable | {} |
| GET | /api/metrics | Counts by state |
| GET | /metrics | Prometheus text |
| POST | /mcp | Authenticated MCP 2026-07-28 JSON-RPC tool inspection subset |

Use POST /api/jobs with your webhook sender's HTTP client and configured token.
A native signed third-party webhook receiver/replay registry is not implemented.

## Workflow DSL

Nodes have id, kind, needs, config, optional condition (when), join (all or settled),
approval prompt, timeout, retry attempts/delay. Config references are objects like
`{"$ref":"outputs.fetch.data"}`. References must target transitive ancestors.
Conditions: eq, ne, lt, lte, gt, gte, contains, exists, all, any, not. No eval,
embedded Python or templated executable shell. A rejected approval skips the node.
A failed dependency skips downstream nodes; use compare (false is a valid
result), conditional branches, settled joins, and alternate agents for recovery.

## Trusted Python plugins

Third-party packages can register an entry point under
`relaygraph.connectors` that returns a list of `Operation` definitions.
A second group, `relaygraph.frameworks`, returns triples
`(name, async_callable, effect)`. Only load plugins you trust; the operator
sets RELAYGRAPH_TRUST_ENTRYPOINTS=1.

```python
from relaygraph.platform.catalog import Operation

def connectors():
    return [Operation("example.read", "Example", "Custom", "Read item",
                      "GET", "/items/{id}", "https://api.example.invalid",
                      auth_env="EXAMPLE_TOKEN")]
```

A package declares `[project.entry-points."relaygraph.connectors"]` in its
pyproject.toml. Use JSON manifests instead for simple REST APIs. Specify trusted
local manifest paths in RELAYGRAPH_MANIFESTS (OS path separator). The
RELAYGRAPH_OPENAPI_IMPORTS variable accepts local JSON config files specifying
spec, namespace, base_url, auth_env and optional auth_kind, allow_local,
service. Importer supports path/query parameters and JSON request bodies only;
resolve references offline and review operation security and effect metadata
before enabling. All non-GET imported operations are treated as writes.

To bring an existing agent: use relaygraph.platform.frameworks.langgraph,
crewai, openai_agents, autogen, google_adk, callable_agent, mcp_tool or a2a_agent
to construct the callable and register it with FrameworkRegistry. Adapters
receive existing, configured agent objects. This avoids requiring every
framework package in the core. Initialize external credentials and agent
sessions in trusted plugin code, and never register an adapter as read-only if
it can mutate external state. The default effect is write.

MCP stdio support is the original client, pinned 2024-11-05. MCPHTTP supports
2026-07-28 stateless JSON responses, not SSE, sampling or full auth discovery.
A2AClient sends explicit JSON-RPC message/send v0.3 requests; remote task
lifecycle, agent card discovery and streaming are not implemented.

## v0.3 agent-facing API

`GET /openapi.json` returns the public schema of the least-privilege workflow
subset. `GET /api/capabilities` describes supported access. `POST /api/jobs`
accepts an optional `Idempotency-Key` header; the key is scoped to an
administrator, agent alias, or webhook alias. See [agent quickstart](agent-quickstart.md)
for token configuration, signed webhook wire format, Python and JS clients, and
the generic MCP stdio adapter. Legacy HTTP MCP remains admin-only inspection.
