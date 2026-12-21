import { useCallback, useEffect, useRef, useState } from "react";

import { sendMessage, type SendPayload } from "../api/chat";
import { normalizeError } from "../api/client";

export interface StreamingState {
  active: boolean;
  text: string;
  stopped: boolean;
  /** 本次流式请求所用的模型，用于气泡标注 */
  model: string;
  webSearch: boolean;
}

interface Options {
  conversationId: number | null;
  /** 流正常结束（done）或中途失败时调用，用于刷新额度 / 重新拉取对话 */
  onStreamFinished?: () => void;
}

const DEBOUNCE_MS = 1000;

export function useChat({ conversationId, onStreamFinished }: Options) {
  const [streaming, setStreaming] = useState<StreamingState>({
    active: false,
    text: "",
    stopped: false,
    model: "",
    webSearch: false,
  });
  const [error, setError] = useState<string | null>(null);
  const [canSend, setCanSend] = useState(true);

  const controllerRef = useRef<AbortController | null>(null);
  const debounceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const stoppedRef = useRef(false);

  useEffect(() => {
    return () => {
      controllerRef.current?.abort();
      if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    };
  }, []);

  const startDebounce = useCallback(() => {
    setCanSend(false);
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    debounceTimerRef.current = setTimeout(() => setCanSend(true), DEBOUNCE_MS);
  }, []);

  const send = useCallback(
    async (payload: SendPayload) => {
      if (conversationId === null) return;
      if (!canSend) return;
      if (!payload.content || payload.content.trim().length === 0) return;

      setError(null);
      stoppedRef.current = false;
      setStreaming({
        active: true,
        text: "",
        stopped: false,
        model: payload.model,
        webSearch: payload.web_search,
      });

      const controller = new AbortController();
      controllerRef.current = controller;

      try {
        await sendMessage(conversationId, payload, controller.signal, (event) => {
          if (stoppedRef.current) return;

          if (event.event === "delta") {
            try {
              const parsed = JSON.parse(event.data) as { text?: string };
              const text = parsed.text ?? "";
              setStreaming((prev) => ({ ...prev, text: prev.text + text }));
            } catch {
              // 坏包忽略，不打断流
            }
          } else if (event.event === "error") {
            try {
              const parsed = JSON.parse(event.data) as { message?: string };
              setError(parsed.message ?? "生成中断，请重新发送");
            } catch {
              setError("生成中断，请重新发送");
            }
          }
        });

        setStreaming((prev) => ({ ...prev, active: false }));
        onStreamFinished?.();
      } catch (err) {
        if (controller.signal.aborted) {
          // 用户主动停止：不算错误
          setStreaming((prev) => ({ ...prev, active: false, stopped: true }));
          onStreamFinished?.();
          return;
        }
        setError(normalizeError(err).message);
        setStreaming((prev) => ({ ...prev, active: false }));
        onStreamFinished?.();
      } finally {
        controllerRef.current = null;
        // 流正常结束或失败都进入 1 秒防抖；用户主动停止不设防抖
        if (!controller.signal.aborted) startDebounce();
      }
    },
    [conversationId, canSend, onStreamFinished, startDebounce],
  );

  const stop = useCallback(() => {
    stoppedRef.current = true;
    setStreaming((prev) => ({ ...prev, stopped: true }));
    controllerRef.current?.abort();
  }, []);

  const clearError = useCallback(() => setError(null), []);

  return { streaming, send, stop, canSend, error, clearError };
}
