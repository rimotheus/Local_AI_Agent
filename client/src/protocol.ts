export type Emotion = "neutral" | "happy" | "sad" | "angry" | "surprised" | "curious" | "thinking" | "shy";

export type ServerEvent = { version: 1 } & (
  | { type: "tool_status"; tool: string; status: "started" | "waiting_approval" | "completed" | "failed"; summary?: string | null; approvalId?: string }
  | { type: "task_status"; status: "running" | "completed" | "failed" }
  | { type: "avatar_state"; state: { emotion: Emotion; intensity: number; speaking: boolean; motion?: string } }
  | { type: "assistant_final"; text: string }
  | { type: "stats"; contextUsed: number; contextMax: number; memoryTokens: number; gpu: { util: number; usedMb: number; totalMb: number } | null }
  | { type: "audio"; wav: string; playbackRate: number; emotion: Emotion; intensity: number }
  | { type: "assistant_delta"; text: string }
  | { type: "error"; code: string; message: string }
);

export type ClientEvent =
  | { type: "auth"; token: string }
  | { type: "user_message"; text: string }
  | { type: "approve_tool" | "reject_tool"; approvalId: string }
  | { type: "cancel_generation" }
  | { type: "voice"; on: boolean }
  | { type: "idle" }
  | { type: "command"; name: "compact" | "status" | "new"; focus?: string };
