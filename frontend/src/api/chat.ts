import { readSSE, type SSEEvent } from "../lib/sse";
import { normalizeError } from "./client";

export interface SendPayload {
  content: string;
  model: string;
  web_search: boolean;
}

/**
 * 发送消息并消费 SSE 流。
 *
 * 不能用 axios：浏览器端 axios 基于 XHR，拿不到可增量读取的流。
 * 429/400 等在流开始前以 JSON 返回，必须先判 res.ok。
 */
export async function sendMessage(
  conversationId: number,
  payload: SendPayload,
  signal: AbortSignal,
  onEvent: (event: SSEEvent) => void,
): Promise<void> {
  const res = await fetch(`/api/conversations/${conversationId}/messages`, {
    method: "POST",
    signal,
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw normalizeError({ response: { status: res.status, data } });
  }

  if (!res.body) {
    throw normalizeError({ request: {} });
  }

  for await (const event of readSSE(res.body)) {
    onEvent(event);
  }
}
