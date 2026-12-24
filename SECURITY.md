# Security

Early-stage local developer software. No multi-tenant authorization, SSO,
full-database encryption, automatic secret redaction, sandbox for trusted plugins,
or security certification is provided.

Use loopback by default. A remote bind requires a strong configured token and
explicit opt-in; deploy behind TLS and restricted network access. The
administrator token exposes run inputs, outputs, workflow configuration and
approvals. Restrict DB and backups at the filesystem level. Never store secrets
in workflow inputs, outputs or manifests. Scope external API credentials to the
minimum permissions.

Enable exact connector operations through the operator allowlist. External
writes are approval gated, not auto-replayed. Approval is not proof of safety:
review the exact proposed input and remote state. Model tools are read-only
according to declared effect, not a complete defense against prompt injection
or a dishonest connector. Operator plugins and MCP servers run with process
permissions and must be trusted. Review OpenAPI imports and network egress.

Uncertain external writes require reconciliation outside RelayGraph. No
exactly-once behavior is promised. Report suspected vulnerabilities privately to
the repository owner without publishing credentials or sensitive data.

Scoped agent tokens can only submit configured workflow versions and read their
own runs, with no approval or registration privilege. Use independent secrets.
Signed webhooks bind the alias, timestamp, event ID and body to a configured
workflow; deduplication records persist indefinitely. Set rate limits at a
trusted TLS proxy and restrict network access. These controls do not constitute
formal tenant isolation or a sandbox.


## v0.5 optional security boundaries

The encrypted credential vault uses a host-managed Fernet key and a scoped
credential-name allowlist. Do not confuse it with VM-level or hardware-backed
credential isolation. The process can decrypt values. Never store the master
key in the database. Workflow/prompt records remain plaintext.

Model planning and workflow design produce untrusted proposals only. Goals
reference registered immutable versions and require administrator activation.
External writes, browser action lists and sandbox job execution retain
independent per-node approval. Review resolved arguments, not only the graph.
Signing authenticates a configured publisher; it does not prove a bundle safe.

The optional container runner requires a digest-pinned trusted local image,
a dedicated Linux runtime, no network, no host mounts, resource limits,
reduced capabilities and an unprivileged container user. It never falls back
to executing code on the host. A container is not a VM or a formal security
certification. Never mount a Docker socket into a publicly accessible app.

The optional browser worker requires dedicated CDP access with enforced
network isolation. The supplied Compose/proxy template is a starting point
for host verification, not a certified sandbox. Restrict CDP to loopback or
a private authenticated network. Application-level URL interception is
defense in depth; validate actual egress policy and Chromium deployment before
use. Browser nodes can cause external side effects even when using a read step.

Personal memory is scoped to configured bearer token identity; group bridges
must use separate dedicated credentials. Credential scopes are not a
multi-tenant or user identity system. Explicit forgetting does not delete
prior prompts, run traces, chat records, external provider history or backups.
