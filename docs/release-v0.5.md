# RelayGraph 0.5.0

## Install

```sh
python -m pip install dist/relaygraph-0.5.0-py3-none-any.whl
relaygraph-platform serve
```

For Node projects use `npm install ./dist/relaygraph-client-0.5.0.tgz`.
The ZIP includes the original v0.4-compatible code, v0.5 source, examples,
tests, CI workflows, deployment templates and both installable packages.

## What changed

- Durable, reviewed, recurring goals and activity history on the existing
  transactional worker queue. Model-assisted goal and workflow draft creation
  remains separate from authorization and execution.
- Scoped explicit personal memory, with remember/forget and per-assistant
  opt-in. No model-generated automatic persistence.
- Signed declarative workflow bundles, with HMAC local trust and optional
  public-key Ed25519 verification; atomic immutable-version registration.
- Downloadable Markdown, text, HTML, JSON and CSV artifacts; bounded
  container-generated artifact envelopes and browser screenshots.
- Optional encrypted credentials at rest and a no-network, resource-bounded,
  digest-pinned container runner with no host fallback.
- Exact-host pinned HTTPS research and reviewed interactive browser action
  lists; dedicated browser/CONNECT proxy deployment template.
- Discord and WhatsApp adapters in addition to Slack/Telegram. Group sessions
  for specifically configured Slack/Telegram/Discord groups. Durable WhatsApp
  webhook queue, signature verification, deduplication and uncertainty handling.
- Studio, REST, CLI and Python/JS/TS SDK extensions. New model drafts and skill
  imports never run automatically. Existing connector, provider, framework and
  MCP interfaces remain available.

## Qualification

88 tests discovered, 87 passed, one skipped: the real Linux
container execution test requires a Docker or Podman runtime and a loaded,
digest-pinned image, neither available in the release environment. The
suite included all prior v0.4 tests, real Chromium Studio tests for the original
and new features, and a Chromium browser-action test on a locally intercepted
HTTPS fixture. No live browser destination was accessed by that fixture.

New tests check reviewed goal activation, concurrency, restarts, recurrence,
rejected approvals, scoped memory, encrypted credentials, atomic signed
bundles and Ed25519 tamper detection, artifact traversal/size/formula controls,
container command restrictions and approval gates, browser action policy,
DNS pinning and destination validation, WhatsApp webhook signature and
durable queue behavior, Discord and group-message fixtures, and model proposal
isolation. Third-party messaging and model behavior use fixtures, not live
accounts. REST integration contract coverage from the existing suite is retained.

Both installable packages were created and installed into a clean smoke
environment. The Python wheel started a local server, opened a database
created using the v0.4 release, retained the historical completed job, and
completed v0.5 goals, memory and artifact operations. The installed npm
package accessed the same local API and exercised goals and memory. The
installed CLI and MCP stdio tool-list handshake worked. The SDK's
TypeScript sample passed strict checking.

## Unverified and production gates

- Live third-party provider/connector credentials, Discord/Slack/Telegram
  messaging, Meta WhatsApp callbacks, vendor-specific OAuth refresh and full
  real-account behavior remain unverified.
- The container harness and browser Compose/CDP/egress deployment are supplied;
  Docker/Podman was not available locally. Run the separately included live
  container test and validate actual browser egress isolation before enabling
  these capabilities. The browser-action implementation was tested with
  genuine Chromium on controlled HTML rather than a live remote CDP account.
- No secure VM, browser password/payment vault, public marketplace, mobile
  application or platform-specific proprietary consumer integration.
- Same-machine SQLite remains the supported data/control plane. General
  tenant isolation, enterprise SSO/RBAC, PostgreSQL multi-host queue, HA,
  provider-specific capacity/quality certification, formal security audit and
  GitHub-hosted CI runs remain open. Do not expose this release to the public
  internet without appropriate security and operational review.

See [competitive coverage](competitive-coverage.md) and
[configuration guide](personal-platform.md). No claim of proprietary product
parity, security certification or exhaustive live integration is made.
