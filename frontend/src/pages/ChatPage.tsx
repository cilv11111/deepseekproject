import { useCallback, useEffect, useRef, useState } from "react";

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
import Composer from "../components/Composer";
import ErrorBanner from "../components/ErrorBanner";
import MessageList from "../components/MessageList";
import { useChat } from "../hooks/useChat";
import { FLASH_MODEL } from "../lib/models";

export default function ChatPage() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [currentId, setCurrentId] = useState<number | null>(null);
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [quota, setQuota] = useState<QuotaResponse | null>(null);
  const [pageError, setPageError] = useState<string | null>(null);

  const currentIdRef = useRef<number | null>(null);
  currentIdRef.current = currentId;

  const refreshCurrentConversation = useCallback(async () => {
    const id = currentIdRef.current;
    if (id === null) return;
    try {
      setDetail(await getConversation(id));
    } catch (err) {
      setPageError((err as Error).message);
    }
  }, []);

  const refreshQuota = useCallback(() => {
    getQuota()
      .then(setQuota)
      .catch((err: Error) => setPageError(err.message));
  }, []);

  const { streaming, send, stop, canSend, error: chatError, clearError } = useChat({
    conversationId: currentId,
    onStreamFinished: () => {
      refreshQuota();
      void refreshCurrentConversation();
    },
  });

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
        if (!cancelled) setPageError(err.message);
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
        if (!cancelled) setPageError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [currentId]);

  async function handleCreate() {
    try {
      const created = await createConversation();
      setConversations((prev) => [created, ...prev]);
      setCurrentId(created.id);
      setDetail({ id: created.id, title: created.title, messages: [] });
    } catch (err) {
      setPageError((err as Error).message);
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
      setPageError((err as Error).message);
    }
  }

  const hasConversation = currentId !== null;
  const bannerError = pageError ?? chatError;

  function closeBanner() {
    setPageError(null);
    clearError();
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
      <ErrorBanner message={bannerError} onClose={closeBanner} />

      <header className="border-b border-zinc-200 px-6 py-3">
        <h1 className="truncate text-sm font-medium text-zinc-800">
          {detail?.title ?? "选择一个对话，或新建一个"}
        </h1>
      </header>

      {detail === null ? (
        <div className="flex flex-1 items-center justify-center">
          <p className="text-sm text-zinc-400">左侧选择一个对话开始聊天</p>
        </div>
      ) : (
        <MessageList
          messages={detail.messages}
          streaming={streaming}
          streamingModel={streaming.model || FLASH_MODEL}
          streamingWebSearch={streaming.webSearch}
        />
      )}

      <Composer
        onSend={send}
        onStop={stop}
        busy={streaming.active}
        canSend={canSend}
        disabled={!hasConversation}
      />
    </ChatLayout>
  );
}
