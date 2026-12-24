# RelayGraph 0.4.0

Use the bundled wheel from the extracted relaygraph folder.

```bash
python -m pip install dist/relaygraph-0.4.0-py3-none-any.whl
relaygraph-platform serve
```

For Node projects use `npm install ./dist/relaygraph-client-0.4.0.tgz`.
The source tree and CI are included. See [application guide](application.md).

## Local validation

Python 3.12 and Node 24. All 69 tests passed with Chromium enabled, no skips.
Browser checks exercised the offline assistant, persisted conversations,
mobile width and workflow submission, approvals, catalog, editor, agent creation,
restricted login and a model fixture. Model HTTP tests used a local fake endpoint.
The TypeScript client usage example passed TypeScript 5.9.3 strict checking.
Slack Bolt 1.31.2 and python-telegram-bot 22.8 imported successfully.
Handlers were exercised with simulated events. No live messages were sent.
Clean installation from wheel and npm archive verified CLI, SDK and MCP chat.
A four-worker run processed 100 requests using 20 unique request keys
with exactly 20 completed jobs. This checks deduplication on one machine.
It does not establish service capacity or guarantee external delivery.

## Boundaries

Local single-host SQLite deployment, scoped bearer tokens, no enterprise SSO
or distributed failover. Administrator access includes all job contents.
Live external models, messaging delivery, external connectors, Docker,
Kubernetes, cross-version CI and an independent security review remain
unverified. Package registries have not been updated. The task library covers
local templates, imports and saved versions. There is no hosted marketplace.
