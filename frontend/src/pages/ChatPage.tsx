import { useCallback, useEffect, useState } from "react";

import {
  createConversation,
  deleteConversation,
  getConversation,
  listConversations,
  type ConversationDetail,
  type ConversationSummary,
} from "../api/conversations";
import { getQuota, type QuotaResponse } from "../api/quota";
import ChatLayout from "../components/ChatLayout";

export default function ChatPage() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [currentId, setCurrentId] = useState<number | null>(null);
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [quota, setQuota] = useState<QuotaResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([listConversations(), getQuota()])
      .then(([list, q]) => {
        if (cancelled) return;
        setConversations(list);
        setQuota(q);
        if (list.length > 0) setCurrentId(list[0].id);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (currentId === null) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    getConversation(currentId)
      .then((d) => {
        if (!cancelled) setDetail(d);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [currentId]);

  const refreshQuota = useCallback(() => {
    getQuota()
      .then(setQuota)
      .catch((err: Error) => setError(err.message));
  }, []);

  async function handleCreate() {
    try {
      const created = await createConversation();
      setConversations((prev) => [created, ...prev]);
      setCurrentId(created.id);
      setDetail({ id: created.id, title: created.title, messages: [] });
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function handleDelete(id: number) {
    try {
      await deleteConversation(id);
      setConversations((prev) => {
        const remaining = prev.filter((c) => c.id !== id);
        if (id === currentId) {
          setCurrentId(remaining.length > 0 ? remaining[0].id : null);
        }
        return remaining;
      });
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <ChatLayout
      items={conversations}
      currentId={currentId}
      quota={quota}
      onSelect={setCurrentId}
      onCreate={handleCreate}
      onDelete={handleDelete}
      onRefreshQuota={refreshQuota}
    >
      {error && (
        <div
          role="alert"
          className="border-b border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700"
        >
          {error}
          <button
            type="button"
            onClick={() => setError(null)}
            className="ml-2 text-xs underline"
          >
            关闭
          </button>
        </div>
      )}

      <header className="border-b border-zinc-200 px-6 py-3">
        <h1 className="truncate text-sm font-medium text-zinc-800">
          {detail?.title ?? "选择一个对话，或新建一个"}
        </h1>
      </header>

      <div className="flex-1 overflow-y-auto px-6 py-4">
        {detail === null ? (
          <p className="text-center text-sm text-zinc-400">
            左侧选择一个对话开始聊天
          </p>
        ) : detail.messages.length === 0 ? (
          <p className="text-center text-sm text-zinc-400">
            这个对话还没有消息
          </p>
        ) : (
          <ul className="space-y-3">
            {detail.messages.map((m) => (
              <li key={m.id} className="text-sm text-zinc-700">
                <span className="mr-2 text-xs text-zinc-400">
                  {m.role === "user" ? "我" : "助手"}
                </span>
                {m.content}
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="border-t border-zinc-200 px-6 py-3 text-xs text-zinc-400">
        输入区（Task 12 实现流式发送）
      </div>
    </ChatLayout>
  );
}
