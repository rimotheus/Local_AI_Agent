import { createInterface } from "node:readline";
import type { ClientEvent, ServerEvent } from "./protocol.js";

const token = process.env.AGENT_TOKEN;
if (!token) throw new Error("Set AGENT_TOKEN");

const ws = new WebSocket("ws://127.0.0.1:8000/ws");
const rl = createInterface({ input: process.stdin, output: process.stdout });
const send = (e: ClientEvent) => ws.send(JSON.stringify(e));
// Strip control characters so model output cannot disguise an approval diff.
const clean = (s: string) => s.replace(/[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/g, "?");
let approvalId: string | undefined;

ws.onopen = () => {
  send({ type: "auth", token });
  console.log("Connected. Type a request, or /cancel.");
};
ws.onclose = () => process.exit(0);
ws.onmessage = (m) => {
  const e = JSON.parse(String(m.data)) as ServerEvent;
  if (e.type === "tool_status") {
    console.log(`[${e.tool}] ${e.status} ${clean(e.summary ?? "")}`);
    approvalId = e.status === "waiting_approval" ? e.approvalId : undefined;
    if (approvalId) console.log("Approve this change? Type y to approve:");
  } else if (e.type === "assistant_final") console.log(`\n${clean(e.text)}\n`);
  else if (e.type === "error") console.log(`Error: ${clean(e.message)}`);
};

rl.on("line", (line) => {
  if (line === "/cancel") {
    approvalId = undefined;
    send({ type: "cancel_generation" });
  } else if (approvalId) {
    send({ type: line.trim().toLowerCase() === "y" ? "approve_tool" : "reject_tool", approvalId });
    approvalId = undefined;
  } else if (line.trim()) send({ type: "user_message", text: line });
});
