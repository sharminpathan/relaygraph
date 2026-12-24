# Current release

See [v0.5 results](release-v0.5.md) for the newest capabilities and qualification.

See [0.4 results](release-v0.4.md) for the latest application, browser and package checks. Earlier results follow.

# Release verification and remaining qualification

Release 0.2.0 is a developer release, not a representation of completed
production certification. This inventory is the implementation contract.

## Verified locally

- Python 3.12 wheel built and installed without runtime dependencies.
- 53 passing automated backend tests; 1 optional browser test gated off in
  the default suite (54 total discovered tests).
- All 72 REST operation definitions exercised against injected transport
  fixtures, including URL construction, declared methods, credential headers,
  and write approval checks. These are *contract tests*, not live API tests.
- OpenAI-compatible provider family, Anthropic and Gemini wire fixture tests;
  model router fallback and configured cost ranking.
- Framework bridge fixtures for LangGraph, CrewAI, OpenAI Agents SDK, AutoGen
  and Google ADK. Optional dependencies and actual hosted agents not used.
- MCP stdio fixture, stateless MCP HTTP JSON client and inspection handler,
  A2A request fixture.
- Durable queue: competing threads, stale lease fencing, retry recovery,
  paused approvals, rejected approvals, uncertain write protection, scheduling,
  memory, structured output, and deterministic assertions.
- Actual loopback HTTP server: authentication, static asset delivery, run
  submission, full approval-to-completion cycle, events, metrics, MCP list.
- JavaScript syntax check with Node 24.
- Synthetic benchmark (one local run, 32 tasks of 20 ms simulated async I/O,
  median of 3): 750.08 ms with one worker, 140.36 ms with eight workers
  (~5.3x). Original in-process graph, 16 tasks: 327.89 ms sequential,
  42.18 ms concurrency eight. No claim about real-world model throughput,
  other frameworks, cost or accuracy.
- Optional browser Playwright smoke attempted; blocked because this
  environment's Chromium launcher has no installed executable. Browser test
  supplied and configured in GitHub CI. Visual layout and interaction have
  not been verified in a real browser in this environment.
- Docker/Kubernetes files supplied; Docker and a cluster are unavailable here
  and are not deployment-certified. GitHub Actions has not run yet.

## Remaining gates before a public production claim

| Area | Actual implementation | Required next qualification |
|---|---|---|
| Providers | 13 adapters; fixture tests for non-Bedrock wire shapes | Real credentials, model-specific capability/usage tests, Bedrock SDK |
| Business tools | 72 fixed executable REST operations over 28 services | Vendor-specific live read/write, pagination, rate limits, OAuth refresh |
| Frameworks | Five fixture-verified callable bridges | Install pinned external SDK versions; test real agent sessions and tools |
| Optional SDK | PostgreSQL, Redis, Neo4j, AWS S3, Chroma, Telegram, Temporal | Provision services and scoped identities; test SDK behavior and TLS |
| Protocols | Pinned MCP stdio/HTTP JSON and A2A request subsets | Full transport and auth compatibility, SSE/streaming, task lifecycle, full A2A server |
| Execution | Durable multiworker SQLite on local disk | PostgreSQL-backed multi-host queue, lease stress tests, operational failover |
| Studio | Bundled interactive graph editor + live API | Real browser E2E, responsive review, accessibility audit |
| Intelligence | Tool allowlists, fixed DAG branches, configured cost/latency routing, independent verification | Learned routing, calibrated confidence, bounded dynamic graph expansion, public real-task benchmarks |
| Memory | Scoped lexical/vector cosine similarity | Versioned embedding schemas, semantic retrieval benchmark and scalable backends |
| Governance | Single-admin token, operator allowlist, approval, no automatic uncertain-write replay | SSO/RBAC/tenancy, signed webhook ingress, secure credential vault, external security audit |
| Observability | Event log, Prometheus counts, explicit metadata-only OTLP export | Live collector/Lightstep/Langfuse connectivity and load tests |
| Ecosystem | Trusted entry-point SDK, manifests, limited OpenAPI import | Hosted discovery/marketplace, signed releases and plugin provenance |

No claim of guaranteed stars, complete coverage of every API, or production SLA.
All public publishing decisions, license and repository name require owner
review. Only release after reviewing constraints on employer IP and outside
activities.

## v0.3 follow-up
The above is the historical v0.2 inventory. See [v0.3 release qualification](release-v0.3.md)
for the current verified SDK, agent credentials, event ingress, input contracts,
discovery and local installation results, and remaining external gates.
