import { api } from "./client";

export interface ConversationSummary {
  id: number;
  title: string;
  updated_at: string;
}

export interface Message {
  id: number;
  role: "user" | "assistant";
  content: string;
  model: string | null;
  web_search: boolean;
  is_complete: boolean;
  created_at: string;
}

export interface ConversationDetail {
  id: number;
  title: string;
  messages: Message[];
}

export async function listConversations(): Promise<ConversationSummary[]> {
  const res = await api.get<ConversationSummary[]>("/api/conversations");
  return res.data;
}

export async function createConversation(): Promise<ConversationSummary> {
  const res = await api.post<ConversationSummary>("/api/conversations");
  return res.data;
}

export async function getConversation(id: number): Promise<ConversationDetail> {
  const res = await api.get<ConversationDetail>(`/api/conversations/${id}`);
  return res.data;
}

export async function deleteConversation(id: number): Promise<void> {
  await api.delete(`/api/conversations/${id}`);
}
