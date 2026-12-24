import {Client, type Run} from "./index.js";
async function exercise(client: Client) {
 const turn = await client.chat("notes-organizer", "1", "TODO: publish");
 const result: Run = await client.wait(turn.id);
 return {result,history:await client.history(turn.thread)};
}
