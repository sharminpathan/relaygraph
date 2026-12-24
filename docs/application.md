# RelayGraph 0.4 user guide

## First session

Install the Python wheel with Python 3.11 or newer and run `relaygraph-platform serve`.
Open http://127.0.0.1:8765 and paste the printed token. Use **Try example notes**
and **Send** to see a first run. The built-in notes-organizer uses deterministic
line grouping and handles prefixes like TODO, Action, Decision and Question.
It works offline. General conversation requires an operator-configured model.

## Create a conversational agent

Choose **Create agent**, give it a stable name and version, select a provider
and specify the model ID supported by your account. Select only the read
tools that agent should have. Provider credentials belong in the worker
environment. For local Ollama, start your own model server and enter the ID
of a model installed there. Saving an agent registers an immutable workflow.
A credential indicator does not establish that a provider or model is reachable.
Use a new version when changing the configuration.

Chat stores turns, inputs, outputs and execution traces in local SQLite.
Each follow-up sends up to eight completed exchanges among the last eight
turns, clipped at 4,000 characters per side, plus the new message, to the
configured model. The history view shows the latest 100 turns. Starting a
new conversation separates context and leaves the earlier history intact.
Avoid sensitive inputs and protect the database and backups.

## Workflows for everyday use

Open **Tasks** to search saved workflows and examples. Open a task to fill
its inputs and run once. Administrators can enter a repeat interval in seconds.
Nested input values and workflows without a declared schema use JSON.
Use **Workflow studio** to edit, import a JSON definition for review or export
a workflow. Inspect every input reference and tool before running an import.
Exports contain the applied definition, including any hard-coded data.
Run history shows results, events and approval requests. An approval allows
the configured write to execute. Rejecting it skips that step.

## SDK, MCP and CLI

With RELAYGRAPH_API_TOKEN set to a scoped credential permitted to use
notes-organizer version 1, run the following.

```sh
relaygraph-client chat notes-organizer 1 'TODO: Review release notes'
```

```python
from relaygraph.sdk import Client
c = Client()
turn = c.chat("notes-organizer","1","TODO: Review release notes",key="unique-01")
print(c.wait(turn["id"], poll=1)["status"])
print(c.history(turn["thread"]))
```

In Node, call client.chat(name, version, message, {thread, key}) and
client.history(thread). MCP stdio and function tools offer relaygraph_assistants
and relaygraph_chat alongside existing workflow tools. Inspect a submitted
turn through relaygraph_run. The REST schema is at /openapi.json.

## Channels

Install the optional integrations with `python -m pip install '.[channels]'`
from the source directory. Use one isolated deployment, state file and
dedicated scoped RelayGraph credential per bot. Configure the API server
with an independent secret in BOT_ACCESS and the following environment.

```sh
export RELAYGRAPH_AGENT_ACCESS='{"notesbot":{"token_env":"BOT_ACCESS","workflows":[["notes-organizer","1"]]}}'
```

In a separate process set RELAYGRAPH_API_TOKEN to that scoped secret,
RELAYGRAPH_ASSISTANT to notes-organizer, RELAYGRAPH_VERSION to 1 and
RELAYGRAPH_SENDERS to a comma-separated list of allowed sender IDs.
The same scoped credential can sign in to the restricted web app.
Everyone using that credential shares one trust boundary, including history.

* Slack requires a bot with direct message access, message.im subscription,
  chat:write, Socket Mode and an app token with connections:write. Set
  SLACK_APP_TOKEN and SLACK_BOT_TOKEN. Run
  `relaygraph-channel slack --db slack.sqlite`.
* Telegram uses private text messages and polling. Set TELEGRAM_BOT_TOKEN
  and run `relaygraph-channel telegram --db telegram.sqlite`. Use a dedicated
  bot with polling enabled and no competing consumers.

Send /new to separate the next conversation. Each bridge serializes requests
and clips replies to 3,500 characters. Running a bridge authorizes automatic
replies to allowed senders. Workflow writes still require approval. Replies
are best effort. A crash after admission can leave an unsent response.
Check run history before retrying. Only simulated message delivery was tested.
