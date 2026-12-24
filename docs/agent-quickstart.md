# Connect an agent, application, or event source

RelayGraph is a self-hosted workflow control plane. An agent supplies inputs to
a versioned workflow, while RelayGraph owns execution, verification and approval.
No provider key is necessary for the offline quickstart.

## 1. Start and register

From the repo, install with `python -m pip install -e .` and select independent
random secrets (e.g. `python -c 'import secrets; print(secrets.token_urlsafe(32))'`).

```sh
export RELAYGRAPH_API_TOKEN='<administrator-secret>'
export DEMO_AGENT_TOKEN='<separate-agent-secret>'
export RELAYGRAPH_AGENT_ACCESS='{"demo":{"token_env":"DEMO_AGENT_TOKEN","workflows":[["evidence-pipeline","2"]]}}'
relaygraph-platform serve
```

In another terminal with the administrator token:
```sh
relaygraph-client init
relaygraph-client workflows
python examples/sdk_quickstart.py
```
The init command registers and executes an offline template. The default
server uses two workers. Studio is at localhost:8765.

## 2. Applications

Python: `from relaygraph.sdk import Client`; Node/TypeScript:
`npm install ./sdk/js` and `import {Client} from "@relaygraph/client"`.
Use an independent scoped token for service integrations.

```python
from relaygraph.sdk import Client
c = Client(token="YOUR_SCOPED_TOKEN")
print(c.workflows())
job = c.submit("evidence-pipeline", "2", {"availability":0.999,"service":"payments"}, key="request-123")
print(c.wait(job)["status"])
```

Use `GET /openapi.json` to generate a client for the agent-facing REST
subset in another language. Use `Idempotency-Key` across retries; same key and
same canonical request return the same job, conflicting inputs return 409.
Keys persist in SQLite; use a distinct key per intentional execution.
Do not put administrator or agent credentials in frontend code.

## 3. MCP and agent skills

Copy `examples/agent-skill/mcp.example.json` into the appropriate local MCP
client configuration, adjusting the executable path and scoped token.
The example is a generic stdio configuration; host-specific installation
and configuration vary. Use the supplied portable SKILL.md as guidance for
hosts that support agent skills. No specific third-party host is certified.

MCP exposes workflow discovery, submission and run inspection. It cannot
register a workflow or approve a run. Use separate operator credentials in
Studio to approve writes. The MCP process uses the HTTP server, so start it
first. The separate pre-existing HTTP JSON MCP endpoint remains an admin-only
inspection subset.

Agent tokens may only invoke explicitly configured name/version pairs and
inspect runs submitted under their own configured agent alias. They cannot
register workflows, enumerate all runs, list schedules, or approve/cancel runs.
Use distinct aliases per trust boundary and never reuse an alias for a
different principal: rotating its token preserves access to its previous runs.
This is not general-purpose tenancy: operators own all data and workflows.

## 4. Signed event ingestion

Register `examples/events/webhook_workflow.json` with the admin CLI. Add the
following environment before launching the HTTP server:
```sh
export RELAYGRAPH_HOOK_SECRET='<random independent secret, at least 32 chars>'
export RELAYGRAPH_WEBHOOKS='{"incoming":{"name":"incoming-event","version":"1","secret_env":"RELAYGRAPH_HOOK_SECRET"}}'
```
Run `python examples/events/send.py`. The receiver only queues its configured
workflow; the entire event JSON becomes inputs.event, and inputs.event_id is
the signed event ID. It cannot change workflow definitions or approve writes.
Header contract: X-RelayGraph-Timestamp (Unix seconds), X-RelayGraph-Event
(stable unique event ID), X-RelayGraph-Signature (sha256=HEX).
HMAC-SHA256 input is the UTF-8 string alias.timestamp.event. followed by the exact
raw body bytes. Five-minute timestamp tolerance; duplicate event IDs are
transactionally deduplicated across restarts. Different content with the same
event ID returns 409. Successful requests return HTTP 202 and a job ID.

This is a generic ingress protocol, not a native Slack/Telegram/WhatsApp bot;
a trusted bridge must authenticate the vendor event and sign the RelayGraph
request. Recurring work can also use the operator schedule API.

## Operational boundary

Keep server local or deploy behind TLS and request rate limits. Bound worker
concurrency and provider budgets. Review every registered workflow's input
references and external effects before sharing access. Scoped tokens are not
a sandbox, and a trusted workflow may access its own configured tools and
credentials. No public multi-tenant hosting or security certification.

Agent credentials have a default fixed-window limit of 120 HTTP requests per
minute per server process. Set `requests_per_minute` in the agent configuration
to change it. `GET /api/usage` (or `Client.usage()`) returns that configured
limit and a durable unique-run count for the caller's alias. This is operational
accounting, not provider token/cost billing. The rate window resets on server
restart; enforce distributed rate limits and spend limits at the infrastructure
and provider layers.

Registered workflows can declare an optional `input_schema` (bounded JSON Schema
subset supporting object properties, required, additionalProperties, array items,
primitive types and descriptions). Submission and schedule creation reject invalid
inputs before enqueuing. Existing workflow versions without schemas remain valid.
The demo workflows use new immutable versions because their input contracts changed.

For direct model function calling rather than MCP, wrap your scoped SDK client:
```python
from relaygraph.agent_tools import AgentTools
tools = AgentTools(c)
openai_chat_tools = tools.definitions("openai")
anthropic_tools = tools.definitions("anthropic")
# Dispatch a model's tool name and parsed argument object:
result = tools.call("relaygraph_workflows", {})
```
Definitions target OpenAI Chat Completions-style functions and Anthropic tool
schemas; the host handles its own model calls and tool result messages.
