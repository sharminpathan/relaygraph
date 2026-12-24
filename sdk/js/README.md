# RelayGraph JS / TypeScript SDK
Install from this checkout: `npm install ./sdk/js` (Node 18+). No dependencies.
Use only from trusted backend code, never expose the administrator token in browser bundles.
```js
import { Client } from "@relaygraph/client";
const client = new Client({token: process.env.RELAYGRAPH_API_TOKEN});
const t = (await client.templates())["evidence-pipeline"];
const id = await client.submitWorkflow(t.workflow,t.inputs);
console.log(await client.wait(id));
```

## Reviewed goals and memory

```js
const draft = await client.createGoal({
  title: "Release review", objective: "Organize the next release",
  steps: [{name: "notes-organizer", version: "1", inputs: {message: "TODO: test"}}]
});
// Display draft.plan and require human review before activation.
// await client.goalAction(draft.id, "activate");
await client.remember("Preference: tone", "Concise");
console.log(await client.memories());
```

Goal creation/activation, signed skill installation and model workflow proposal
are administrator-only. Keep credentials server-side. The assistant must opt in
to saved memory. Scoped credentials can only access their own memory.
