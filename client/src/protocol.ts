export type Emotion = "neutral" | "happy" | "sad" | "angry" | "surprised" | "curious" | "thinking";

export type ServerEvent = { version: 1 } & (
  | { type: "tool_status"; tool: string; status: "started" | "waiting_approval" | "completed" | "failed"; summary?: string | null; approvalId?: string }
  | { type: "task_status"; status: "running" | "completed" | "failed" }
  | { type: "avatar_state"; state: { emotion: Emotion; intensity: number; speaking: boolean } }
  | { type: "assistant_final"; text: string }
  | { type: "error"; code: string; message: string }
);

export type ClientEvent =
  | { type: "auth"; token: string }
  | { type: "user_message"; text: string }
  | { type: "approve_tool" | "reject_tool"; approvalId: string }
  | { type: "cancel_generation" };
