/*
 * SkyOps detailed comment: Defines typed frontend API helpers for Agent Copilot.
 * The conversation_id is passed back on each turn so the backend can maintain
 * Redis/in-memory hierarchical memory across multi-turn dialogue.
 */
import { API_BASE, apiPost } from "./client";

export function sendAgentMessage(message: string, conversationId?: string) {
  return apiPost("/api/agent/chat", {
    user_id: "operator_001",
    message,
    conversation_id: conversationId,
    context: { site_id: "solar_site_A", conversation_id: conversationId },
  });
}

type AgentStreamHandlers = {
  onMeta?: (event: Record<string, unknown>) => void;
  onProgress?: (event: Record<string, unknown>) => void;
  onToken?: (token: string) => void;
  onDone?: (event: Record<string, unknown>) => void;
};

function requestBody(message: string, conversationId?: string) {
  return {
    user_id: "operator_001",
    message,
    conversation_id: conversationId,
    context: { site_id: "solar_site_A", conversation_id: conversationId },
  };
}

export async function streamAgentMessage(message: string, conversationId: string | undefined, handlers: AgentStreamHandlers) {
  const response = await fetch(`${API_BASE}/api/agent/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(requestBody(message, conversationId)),
  });
  if (!response.ok || !response.body) throw new Error("POST /api/agent/chat/stream failed");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  function consumeEvent(rawEvent: string) {
    const dataLines = rawEvent
      .split("\n")
      .map((line) => line.trim())
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trim());
    if (!dataLines.length) return;
    const event = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
    if (event.type === "meta") handlers.onMeta?.(event);
    if (["progress", "task_start", "task_complete", "task_failed", "task_graph_complete", "trace"].includes(String(event.type))) handlers.onProgress?.(event);
    if (event.type === "token") handlers.onToken?.(String(event.content ?? ""));
    if (event.type === "done") handlers.onDone?.(event);
  }

  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done });
    const events = buffer.split("\n\n");
    buffer = events.pop() ?? "";
    for (const rawEvent of events) consumeEvent(rawEvent);
    if (done) break;
  }
  if (buffer.trim()) consumeEvent(buffer);
}
