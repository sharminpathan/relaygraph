# RelayGraph v0.5 competitive capability coverage

The target is a one-stop open-source agent application and infrastructure
platform, not a clone of proprietary applications or a claim that their APIs
are available. RelayGraph retains v0.4's runtime, connectors, model adapters,
framework bridges, visual Studio, REST, MCP, Python and JavaScript interfaces.
The benchmark set is OpenClaw, Muse, Manus, Instinct, Google Spark, ChatGPT,
Claude, Grok Bot, Wabi, Wajo, n8n and Dify.

| Benchmark capability | RelayGraph implementation | Qualification and remaining difference |
|---|---|---|
| OpenClaw: self-hosted personal agents, channels, skills | Local Studio/CLI, private Slack/Telegram/Discord/WhatsApp bridges; signed declarative skill bundles; trusted plugin interface | Channel handlers/queue tested with fixtures; no live delivery or public skill marketplace |
| Meta Muse: ongoing goals and proactive work | Durable reviewed goals over immutable workflows; optional model-assisted planning; recurring cadence; goal activity and run links | Explicit activation, no unreviewed dynamic expansion; notifications are in Studio or approved connector steps, not ambient monitoring |
| Meta Muse: secure delegated execution and credential controls | Isolated digest-pinned, networkless container runner; separate browser worker/egress proxy; optional encrypted host vault; resolved-argument review and write approval | Container is not a VM, no independent penetration test, no consumer password broker, cloud/browser deployment must be qualified |
| Manus: multi-step autonomous execution and real outputs | Persisted DAG jobs and sequential goal steps; artifact nodes, downloadable Markdown/CSV/JSON/text/HTML, container-generated binary artifacts, browser screenshots | Office/PDF generation depends on an operator-approved image with appropriate libraries; no automatic task-specific software installation |
| Instinct: conversations and group coordination | Four native channel adapters; explicitly configured group sessions for Slack/Telegram/Discord; shared opt-in memories under a common scoped credential | No iMessage/RCS, no group-to-personal data sharing, no global identity service |
| Google Spark: assistant connected to daily services | Provider-agnostic assistant; Google Gemini, Gmail, Calendar, Drive and other catalog operations as available; scheduling | Provider credentials and service-specific integrations required; no privileged Google consumer-app access |
| ChatGPT: work in apps, browser, files and artifacts | Read-only HTTPS research, approved browser actions, artifacts and API-connected tools; persistent conversation history and workflow design | No account takeover, dynamic computer desktop use, turnkey OAuth, native media generation or office suite parity |
| Claude: agent development, tools and MCP | Anthropic adapter, MCP stdio and HTTP subset, framework adapters, approved code and browser workflow nodes | No claim of full MCP protocol conformance or Claude-specific product integration |
| Grok Bot, Wabi, Wajo: easy consumer assistant | Local chat-first Studio, memory controls, recurring goals and simple task forms | No native mobile app, voice UI, managed hosting, or seamless account linking |
| n8n/Dify: visual automation and extensibility | Workflow Studio, reusable steps, REST/OpenAPI import, signed workflow bundles, triggers, provider routing, approvals and traces | No equivalent marketplace breadth, fully graphical handling of every schema, or enterprise scale |

## Design decisions

- Plans are immutable once created, activate only after explicit review, and
  reference registered workflow versions. No arbitrary code is trusted because
  a model proposes it. Users can generate a workflow draft and review its JSON.
- Personal memories are explicit, scoped to an access token and opt-in per
  assistant. They are not automatically inferred or stored by a model.
- The optional encrypted vault is operator-only; the key comes from an external
  environment/secret manager. It is not full database encryption.
- Browser navigation, click and fill are approval-gated. The URL policy is an
  additional layer, not a substitute for network isolation. The optional
  dedicated browser/CONNECT proxy deployment must be validated on the host.
- Sandboxed code runs only in an operator-configured digest-pinned container
  without network, host mounts, or injected credentials. There is no host
  subprocess fallback. Output is treated as untrusted and downloaded.
- A single-machine SQLite queue is retained. This is an open-source developer
  release, not a certified distributed or multi-tenant hosted service.

See [personal platform guide](personal-platform.md) for setup and
[release qualification](release-v0.5.md) for actual test results and blockers.
