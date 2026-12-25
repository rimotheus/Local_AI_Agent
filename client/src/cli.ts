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

function bar(label: string, used: number, max: number, note = "") {
  const share = Math.min(used / max, 1);
  const filled = Math.round(share * 20);
  const color = share > 0.85 ? 31 : share > 0.65 ? 33 : 32; // red, yellow, green
  console.log(`${label} \x1b[${color}m${"█".repeat(filled)}${"░".repeat(20 - filled)}\x1b[0m ` +
    `${Math.round(share * 100)}% (${used}/${max}) ${note}`);
}

ws.onopen = () => {
  send({ type: "auth", token });
  console.log("Connected. Commands: /status /compact [focus] /new /cancel");
};
ws.onclose = () => process.exit(0);
ws.onmessage = (m) => {
  const e = JSON.parse(String(m.data)) as ServerEvent;
  if (e.type === "tool_status") {
    console.log(`[${e.tool}] ${e.status} ${clean(e.summary ?? "")}`);
    approvalId = e.status === "waiting_approval" ? e.approvalId : undefined;
    if (approvalId) console.log("Approve this change? Type y to approve:");
  } else if (e.type === "stats") {
    bar("CTX ", e.contextUsed, e.contextMax, `memory ~${e.memoryTokens}`);
    if (e.gpu) bar("VRAM", e.gpu.usedMb, e.gpu.totalMb, `MB, GPU ${e.gpu.util}%`);
    if (e.contextUsed > e.contextMax * 0.75) console.log("Context is getting full: try /compact or a smaller request.");
  } else if (e.type === "assistant_final") console.log(`\n${clean(e.text)}\n`);
  else if (e.type === "error") console.log(`Error: ${clean(e.message)}`);
};

rl.on("line", (line) => {
  const command = line.trim().match(/^\/(compact|status|new)(?:\s+(.*))?$/);
  if (command) {
    send({ type: "command", name: command[1] as "compact" | "status" | "new", focus: command[2] });
  } else if (line === "/cancel") {
    approvalId = undefined;
    send({ type: "cancel_generation" });
  } else if (approvalId) {
    send({ type: line.trim().toLowerCase() === "y" ? "approve_tool" : "reject_tool", approvalId });
    approvalId = undefined;
  } else if (line.trim()) send({ type: "user_message", text: line });
});
