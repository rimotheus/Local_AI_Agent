import type { ClientEvent, ServerEvent } from "../../client/src/protocol";
import type { Mood } from "./avatar";
import { speak, stopSpeech, unlockAudio } from "./speech";

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const input = $<HTMLTextAreaElement>("input"), send = $<HTMLButtonElement>("send"), stop = $<HTMLButtonElement>("stop");

// start.ps1 passes the token after '#', which the browser never sends to a server.
const fromUrl = new URLSearchParams(location.hash.slice(1)).get("token");
if (fromUrl) { sessionStorage.setItem("token", fromUrl); history.replaceState(null, "", location.pathname); }
const token = sessionStorage.getItem("token");

let avatar: { setMood(m: Mood): void; play(name: string): void; still(): void; react(m: Mood, level: number): void; setMouth(v: number | null): void } | undefined;
let timer = 0, commandPending = false;
function mood(m: Mood) {
  clearTimeout(timer);
  avatar?.setMood(m);
  if (m !== "neutral" && m !== "thinking" && m !== "curious")
    timer = window.setTimeout(() => avatar?.setMood("neutral"), 8000);
}
import("./avatar").then(async (a) => { avatar = await a.createAvatar($("stage")); })
  .catch((e) => { $("stage").textContent = `Avatar unavailable (chat still works): ${e.message}`; });

// Always textContent, never innerHTML: model and file text is untrusted.
const clean = (s: string) => s.replace(/[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/g, "?");
function add(text: string, cls = "") {
  const div = Object.assign(document.createElement("div"), { className: cls, textContent: clean(text) });
  $("log").append(div);
  div.scrollIntoView({ block: "end" });
  return div;
}
function setBusy(busy: boolean, label = busy ? "Working…" : "Ready") {
  send.disabled = busy;
  stop.disabled = !busy;
  $("state").textContent = label;
}
const closeApprovals = () => document.querySelectorAll<HTMLButtonElement>(".approval button").forEach((b) => (b.disabled = true));

let bubble: HTMLElement | undefined;   // reply currently being streamed
const ws = new WebSocket("ws://127.0.0.1:8000/ws");
const emit = (e: ClientEvent) => ws.send(JSON.stringify(e));

function approval(tool: string, summary: string, approvalId: string) {
  const box = add(`Allow ${tool}?`, "approval");
  const pre = document.createElement("pre");
  for (const line of clean(summary).split("\n")) {
    const cls = line.startsWith("+") ? "add" : line.startsWith("-") ? "del" : "";
    pre.append(Object.assign(document.createElement("div"), { className: cls, textContent: line || " " }));
  }
  const row = Object.assign(document.createElement("div"), { className: "row" });
  for (const [label, type] of [["Approve", "approve_tool"], ["Reject", "reject_tool"]] as const) {
    const button = Object.assign(document.createElement("button"), { textContent: label });
    button.onclick = () => { emit({ type, approvalId }); closeApprovals(); setBusy(true); mood("thinking"); };
    row.append(button);
  }
  box.append(pre, row);
  box.scrollIntoView({ block: "nearest" });
}

ws.onopen = () => {
  if (!token) return void (setBusy(true, "No token. Open the page with start.ps1."), ws.close());
  emit({ type: "auth", token });
  emit({ type: "voice", on: voice.checked });
  setBusy(false);
};
ws.onclose = () => { closeApprovals(); setBusy(true, "Disconnected. Restart start.ps1."); stop.disabled = true; };

ws.onmessage = (m) => {
  const e = JSON.parse(m.data) as ServerEvent;
  if (e.type === "tool_status") {
    if (e.status === "waiting_approval" && e.approvalId) {
      approval(e.tool, e.summary ?? "", e.approvalId);
      setBusy(true, "Waiting for your approval");
      mood("curious");
    } else {
      if (e.status !== "started") closeApprovals();
      add(`${e.tool} ${e.status} ${e.summary ?? ""}`, "note");
    }
  } else if (e.type === "task_status") {
    if (e.status === "running") { setBusy(true); mood("thinking"); return; }
    closeApprovals();
    setBusy(false);
    if (e.status === "failed") mood("sad");
    else timer = window.setTimeout(() => avatar?.setMood("neutral"), 12000);
  } else if (e.type === "assistant_final") {
    if (bubble) bubble.textContent = clean(e.text);
    else add(e.text);
    bubble = undefined;
  } else if (e.type === "assistant_delta") {
    bubble ??= add("");
    bubble.textContent += clean(e.text);
    bubble.scrollIntoView({ block: "end" });
  } else if (e.type === "stats") {
    $<HTMLMeterElement>("ctx").value = e.contextUsed / e.contextMax;
    $("ctxText").textContent = `${e.contextUsed} of ${e.contextMax}`;
    if (e.gpu) {
      $<HTMLMeterElement>("vram").value = e.gpu.usedMb / e.gpu.totalMb;
      $("vramText").textContent = `${e.gpu.usedMb} of ${e.gpu.totalMb} MB`;
    }
    if (commandPending) { commandPending = false; setBusy(false); }
  } else if (e.type === "audio") {
    if (voice.checked) speak(e.wav, e.playbackRate, (v) => avatar?.setMouth(v),
      () => { clearTimeout(timer); avatar?.react(e.emotion as Mood, e.intensity); });
  } else if (e.type === "avatar_state") {
    if (e.state.motion) avatar?.play(e.state.motion);
    else if (e.state.speaking) avatar?.react(e.state.emotion as Mood, e.state.intensity);
  } else if (e.type === "error") {
    add(e.message, "error");
    if (e.code !== "busy" && e.code !== "tts") { setBusy(false); mood("sad"); }
  }
};

const voice = $<HTMLInputElement>("voice");
voice.onchange = () => {
  unlockAudio();
  if (!voice.checked) stopSpeech();
  if (ws.readyState === WebSocket.OPEN) emit({ type: "voice", on: voice.checked });
};
document.addEventListener("keydown", (e) => { if (e.key === "Escape") stopSpeech(); });

function command(name: "compact" | "status" | "new", focus?: string) {
  if (send.disabled) return;
  commandPending = true;
  setBusy(true);
  emit({ type: "command", name, focus });
  if (name === "new") $("log").replaceChildren();
}
function submit() {
  const text = input.value.trim();
  if (/^(\/still|stop|stop (moving|dancing|it))[.!]?$/i.test(text)) {   // no model needed
    input.value = "";
    avatar?.still();
    stopSpeech();
    return;
  }
  if (/^(\/still|stop|stop (moving|dancing|it))[.!]?$/i.test(text)) {   // no model needed
    input.value = "";
    avatar?.still();
    stopSpeech();
    return;
  }
  if (!text || send.disabled) return;
  input.value = "";
  const cmd = text.match(/^\/(compact|status|new)(?:\s+(.*))?$/);
  if (cmd) return command(cmd[1] as "compact" | "status" | "new", cmd[2]);
  bubble = undefined;
  add(text, "user");
  stopSpeech();
  if (voice.checked) unlockAudio();
  setBusy(true);
  emit({ type: "user_message", text });
}
// Autonomy, off by default: at most one remark per quiet spell, while the tab is visible.
const chatty = $<HTMLInputElement>("chatty");
let quietSince = Date.now(), remarked = false;
const active = () => { quietSince = Date.now(); remarked = false; };
document.addEventListener("keydown", active);
document.addEventListener("pointerdown", active);
window.setInterval(() => {
  if (!chatty.checked || remarked || send.disabled || document.hidden) return;
  if (ws.readyState !== WebSocket.OPEN || Date.now() - quietSince < 5 * 60_000) return;
  remarked = true;
  bubble = undefined;
  emit({ type: "idle" });
}, 15_000);
send.onclick = () => { bubble = undefined; submit(); };
input.onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); } };
stop.onclick = () => { avatar?.still(); stopSpeech(); emit({ type: "cancel_generation" }); closeApprovals(); };
document.querySelectorAll<HTMLButtonElement>("[data-cmd]").forEach((b) => (b.onclick = () => command(b.dataset.cmd as "compact" | "new")));
