# Personal agents and reviewed automation

## Run the application

From the extracted archive:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install dist/relaygraph-0.5.0-py3-none-any.whl
relaygraph-platform serve
```

Open http://127.0.0.1:8765 with the printed local access token. The example
notes assistant and report-artifact task work without any external credentials.
Mac, Linux and Windows may have different activation commands. Optional
capabilities remain disabled until configured.

## Goals and proactive work

In **Tasks**, register reusable workflows or use the Studio to save versions.
In **Goals**, enter an objective, add registered workflow steps and fill their
input forms, then save a draft. Optionally request a model-generated proposal
using a configured model. Inspect the exact plan before pressing **Activate**.
The optional start date and repeat interval are evaluated by the worker
(no worker means no execution). A recurring goal coalesces missed intervals
rather than accumulating an unbounded backlog. Steps run sequentially; each
step may be a parallel DAG. Inputs are fixed in the reviewed plan. To change a
plan, create a new draft; no automatic generation of new executable steps.

A paused goal does not submit additional jobs. It cannot undo an in-flight
job. Cancellation stops future submissions but does not roll back existing
work. Inspect current runs and manually cancel them when possible. Failed,
uncertain or explicitly rejected steps block a goal; no automatic retry of
external writes occurs. Inspect the event history and create a new reviewed
plan only after reconciliation.

```sh
export RELAYGRAPH_API_TOKEN=...   # same admin token used on the server
relaygraph-client register examples/workflows/report_artifact.json
relaygraph-client create-goal examples/goals/review_release.json
relaygraph-client goals
relaygraph-client goal-action GOAL_ID activate
```

API: `GET/POST /api/goals`, `GET /api/goals/{id}`, `GET /api/goals/{id}/events`,
`POST /api/goals/{id}/{activate|pause|resume|cancel}`, and
`POST /api/goals/propose`. The proposal returns a planning job ID, and its
structured output is a draft, not an authorized action. Admin access required.
Python/JS clients implement these methods.

## Memory

In **Memory**, explicitly store details or preferences, then create an assistant
with **Use relevant saved memories** checked. The selected provider sees
matching memory text in the prompt, so do not store passwords, keys or other
sensitive information. A preference key beginning with "Preference" is eligible
even without a lexical match. Memory belongs to the exact RelayGraph token
scope, not a global person identity. A scoped channel credential may share its
memories across the same user's configured channels. Use one dedicated token
per independent user/group. Never reuse a private token for a group.

Forget removes the saved memory from future retrieval. It does not remove
historical messages, jobs, prior prompt snapshots, remote provider history or
backups. This is not a full privacy deletion facility.

```sh
relaygraph-client remember "Preference: formatting" "Concise reports"
relaygraph-client memories
relaygraph-client forget "Preference: formatting"
```

## Workflow drafting and reusable skills

In Workflow Studio choose **AI draft**, configure a model and describe the
desired workflow. Generated JSON is presented for review; review every node
and argument before Apply JSON and Save version. The operator allowlist
continues to apply. Proposals cannot automatically register or run code.

The Skills catalog accepts **signed declarative workflow bundles**; importing a
bundle registers its versions atomically but never starts a workflow or
installs executable plugins. A signature authenticates the configured publisher,
not the safety of their workflows. Review the manifest and imported operations.

For local shared-secret signing (not recommended for public publisher distribution):

```sh
export RELAYGRAPH_SKILL_SIGNING_KEY=... # at least 32 characters
relaygraph-skill examples/skills/report_manifest.json signed-report.json
export RELAYGRAPH_SKILL_KEYS='{"ExamplePublisher":"RELAYGRAPH_SKILL_SIGNING_KEY"}'
# Start/restart server with this operator trust configuration.
relaygraph-client install-skill signed-report.json
```

Public distribution: install `relaygraph[vault]` for cryptography. Use a
publisher's base64-encoded 32-byte raw Ed25519 private key in the signing
process with `relaygraph-skill --ed25519 --key-env PUBLISHER_PRIVATE_KEY manifest.json signed.json`.
The server receives only the corresponding independently verified base64
32-byte public key, e.g.
`RELAYGRAPH_SKILL_PUBLIC_KEYS='{"ExamplePublisher":"PUBLISHER_PUBLIC_KEY"}'`.
Do not copy a publisher's private key to the verification server.
This release provides a local catalog, not an internet marketplace.

## Artifacts

The offline task `report-artifact` generates an editable Markdown file.
The workflow node `artifact` supports txt, md, csv, json and html. Results
are bounded content envelopes with filenames, MIME labels, SHA-256 hashes and
base64 bytes. Run History exposes Download buttons. Use the Python SDK
`client.artifacts(job_id)` to read validated artifact envelopes. Treat
downloaded HTML/PDF/Office files as untrusted content and open them safely.
The optional sandbox can emit additional bounded file types from installed
libraries.

## Secure credential storage (optional)

```sh
python -m pip install 'dist/relaygraph-0.5.0-py3-none-any.whl[vault]'
# Generate a Fernet key once and keep it in a durable external secret manager.
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
# Set RELAYGRAPH_VAULT_KEY for both CLI and worker; never commit it.
relaygraph-vault set OPENAI_API_KEY
relaygraph-vault list                  # Credential names only
relaygraph-vault remove OPENAI_API_KEY
```

Recognized provider and connector credential names are allowlisted. An operator
may add custom credential names with RELAYGRAPH_VAULT_ALLOWED. Direct environment
values take precedence. The vault encrypts only credential values, not run
data, database metadata, or backups. The worker can decrypt them; this is not
hardware-backed credential isolation. Preserve the master key securely.
The CLI uses the same --db path as the worker. Browser sessions do not access
this vault. Do not paste passwords into workflow data.

## Isolated Python execution (optional)

Use a dedicated Linux Docker/Podman host with its security profiles enabled.
A trusted locally loaded Python image must be pinned by local image ID or
repository digest; never run an unreviewed image.

```sh
docker pull python:3.12-slim
export RELAYGRAPH_SANDBOX_IMAGE="$(docker image inspect --format '{{.Id}}' python:3.12-slim)"
relaygraph-platform serve
```

Register `examples/workflows/sandbox_report.json`; submit a run with
`{"rows":[["Name","Status"],["Release","Ready"]]}`. Review the resolved
program and inputs and approve separately. The program reads /work/input.json
and writes regular files into /work/artifacts. It runs with no network or host
mounts, read-only image filesystem, bounded scratch, reduced capabilities,
resource limits, non-root identity and no injected environment secrets. Office
or PDF creation requires a trusted custom image with the relevant libraries
already installed. There is no host-execution fallback. Do not grant a shared
web server a Docker socket; run sandbox workers using an operator-controlled
dedicated runtime. The container boundary is not equivalent to a VM.

## Web research and reviewed browser actions

For unauthenticated text extraction, configure exact public DNS names:
`RELAYGRAPH_WEB_HOSTS=example.com,www.example.com`. The web node and optional
web.read agent tool use pinned public IPs, verified TLS, no cookies or redirects.
Register `examples/workflows/web_research.json` and pass an approved URL.
This is text extraction, not arbitrary browser access.

For interactive actions install the browser extra and provision a dedicated
remote Chromium/Playwright CDP worker. Example deployment template
`deploy/browser.compose.yaml` connects a private-network browser to a narrow
CONNECT egress proxy with exact host allowlist and IP pinning. CDP is bound to
loopback only; never publish it on the public internet. Validate the actual
deployment's network policy, Chromium startup, CDP connectivity, forbidden
host/private-network denial and browser isolation before enabling actions.

```sh
python -m pip install 'dist/relaygraph-0.5.0-py3-none-any.whl[browser]'
export RELAYGRAPH_BROWSER_HOSTS=example.com,www.example.com
docker compose -f deploy/browser.compose.yaml up --build -d
# Only after validating actual network isolation:
export RELAYGRAPH_BROWSER_CDP=http://127.0.0.1:9222
export RELAYGRAPH_BROWSER_EGRESS_ENFORCED=1
relaygraph-platform serve
```

Register `examples/workflows/browser_reviewed.json` with an allowlisted URL,
then review/approve the browser node. Supported actions: goto, click, fill,
read and screenshot. A fresh context is used, downloads/service workers and
WebSocket routes are blocked, and the context closes after use. User-entered
credentials are not brokered. Browser actions can perform remote changes;
every action list requires independent approval. Playwright application routing
alone is not a network security boundary. The optional Docker deployment is
provided but not live-certified in the release environment.

## Messaging and groups

The existing Slack and Telegram bridges are retained. Install the channels
extra for Discord and Telegram/Slack SDK dependencies. Use a dedicated
scoped credential and durable DB for each bridge. Discord needs a bot token
and the relevant Message Content Intent; set DISCORD_BOT_TOKEN and run
`relaygraph-channel discord --db discord.sqlite`. DMs are the default.
An explicitly configured RELAYGRAPH_GROUP_ID permits exactly one
Slack/Telegram/Discord group instead of private chats; every sender must be
allowlisted, and all share the configured group conversation. Do not share
private user memories with that group. Discord disables automated mentions.

For WhatsApp Cloud API configure WHATSAPP_PHONE_ID, WHATSAPP_TOKEN,
WHATSAPP_API_VERSION (the Graph API version supported by your account),
WHATSAPP_APP_SECRET and WHATSAPP_VERIFY_TOKEN. Configure the sender allowlist
with exact provider identifiers. Run
`relaygraph-channel whatsapp --db whatsapp.sqlite --port 8766`. Expose only
the /whatsapp callback through a controlled TLS reverse proxy; the internal
listener is loopback. Signed events are persisted and deduplicated, then replies
are processed asynchronously by the dedicated bridge. Use a single consumer
per queue. Failed or uncertain deliveries are marked attention, never
automatically replayed. WhatsApp is private messaging only. The operator must
configure the approved app/webhook and comply with vendor messaging rules.

These are native adapter code paths, not evidence of live service certification.
