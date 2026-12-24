# v0.3 release candidate: developer distribution and agent gateway

## Product thesis
OpenClaw's publicly documented properties include local hosting, control of
state and credentials, interchangeable model providers, messaging channels,
plugins and agent skills. These are observable product properties, not causal
proof that any one feature drives popularity. Source: https://github.com/openclaw/openclaw
and https://github.com/openclaw/openclaw/blob/main/docs/help/faq/what-is-openclaw.md
(accessed December 24, 2026).

RelayGraph prioritizes a complementary adoption path: reusable governed
execution so other agents, applications and event sources can invoke the same
versioned workflow. Make the local demonstration immediate, keep integration
contracts portable, and keep operator approval independent from agents.
No attempt is made to clone OpenClaw's personal assistant interface.

## Implementation
- Python client, CLI, JavaScript/TypeScript SDK with declarations, public agent
  OpenAPI schema, agent-facing function definitions and stdio MCP adapter.
- Explicit JSON-schema input contracts with compatibility for older specs.
- Agent access configuration scoped to exact workflow versions and own runs.
  Administrative registration, approval, schedule changes and global run
  enumeration remain inaccessible to scoped agents.
- Signed event ingestion with timestamp and exact body binding, persistent
  event deduplication, and idempotent API submit.
- Per-agent local request quotas and durable run accounting.
- Portable agent skill and example MCP config, complete CLI/SDK quickstarts.
- Existing control plane, integrations, runtime, Studio, and safety checks
  retained; existing templates versioned for new input contracts.

## Exact qualification boundary
This is a candidate for a local/self-hosted developer launch, not a certified
enterprise or hosted multi-tenant production release. Critical external
qualification still required: live browser E2E, Docker/Kubernetes deployments,
real third-party agent host and provider credentials, browser/mobile
accessibility, and external security review. Remote operation requires a
trusted TLS proxy with rate and body-size limits. SQLite remains a local
single-host store. The scoped agent quota is in-memory per server process,
and run accounting is not a billing system. A generic signed webhook bridge
is not a native chat bot, and no real Slack, Telegram, WhatsApp, OpenClaw or
other specific client integration is claimed. No registry publication has
been performed. Review name, package name, license, dependency provenance,
and employer IP constraints before making public.

## Validation on December 24, 2026

- 65 tests discovered: 64 passed, 1 optional browser smoke skipped in default
  suite. Explicit browser smoke attempted and failed at browser launch because
  the supplied Chromium wrapper pointed to a missing executable. No UI result
  is asserted.
- Real local HTTP integration: SDKs in Python and Node, subprocess MCP stdio,
  signed ingress, input validation, scoped authorization, approval separation,
  rate limiting, durable replay rejection and 20 concurrent duplicate submits.
- Previous fixture coverage for connector/provider/framework wire contracts
  remains in the passing suite. No actual external credentials used.
- Synthetic control-plane benchmark: 32 tasks with 20 ms simulated I/O, median
  of three trials, 749.46 ms with one worker and 151.88 ms with eight workers
  (~4.93x). In-process graph: 326.61 ms sequential and 42.11 ms parallel, median
  of five. Synthetic timings are not external-provider throughput.
- JS syntax checks and npm package dry run succeeded; TypeScript declarations
  supplied but no TypeScript compiler available in this environment.
- Python wheel built and smoke-tested from an isolated clean environment,
  starting the installed server, registering the offline template, and waiting
  for administrator and scoped-agent runs to complete.
