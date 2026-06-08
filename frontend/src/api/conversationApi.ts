/*
 * SkyOps detailed comment: Defines typed frontend API helpers for conversation memory.
 */
import { apiGet } from "./client";

export type ConversationHistoryItem = {
  conversation_id: string;
  title: string;
  active_route?: string | null;
  active_intent?: string | null;
  turn_count: number;
  last_message: string;
  created_at: string;
  updated_at: string;
};

export type ConversationTurn = {
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  created_at: string;
};

export type ConversationMemory = {
  conversation_id: string;
  short_term: ConversationTurn[];
};

export function listConversations(userId = "operator_001") {
  return apiGet<{ items: ConversationHistoryItem[] }>(`/api/conversations?user_id=${encodeURIComponent(userId)}`);
}

export function getConversationMemory(conversationId: string, userId = "operator_001") {
  return apiGet<ConversationMemory>(`/api/conversations/${encodeURIComponent(conversationId)}/memory?user_id=${encodeURIComponent(userId)}`);
}
