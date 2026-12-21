import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api/quota", () => ({
  getQuota: vi.fn(),
}));

import { getQuota } from "../api/quota";
import { useChat } from "./useChat";

function makeSSEResponse(chunks: string[], init: { status?: number; contentType?: string } = {}) {
  const { status = 200, contentType = "text/event-stream" } = init;
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
        // 让出事件循环，便于测试在流进行中调用 stop()
        await Promise.resolve();
      }
      controller.close();
    },
  });
  return new Response(stream, {
    status,
    headers: { "content-type": contentType },
  });
}

function jsonResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const DELTA = (text: string) =>
  `event: delta\ndata: ${JSON.stringify({ text })}\n\n`;

const DONE = `event: done\ndata: ${JSON.stringify({ usage: null, quota: null })}\n\n`;

beforeEach(() => {
  vi.mocked(getQuota).mockReset();
  vi.mocked(getQuota).mockResolvedValue({
    flash: { limit: 80, used: 1, remaining: 79 },
    pro: { limit: 50, used: 0, remaining: 50 },
    search: { limit: 30, used: 0, remaining: 30 },
  });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("useChat", () => {
  it("delta 事件追加到流式气泡", async () => {
    const { result } = renderHook(() =>
      useChat({ conversationId: 1, onStreamFinished: vi.fn() }),
    );

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(makeSSEResponse([DELTA("你"), DELTA("好"), DONE])),
    );

    await act(async () => {
      await result.current.send({ content: "你好", model: "deepseek-flash", web_search: false });
    });

    await waitFor(() => expect(result.current.streaming.active).toBe(false));
    expect(result.current.streaming).toMatchObject({ text: "你好", stopped: false });
  });

  it("done 后调用 onStreamFinished（用于刷新额度）", async () => {
    const onFinished = vi.fn();
    const { result } = renderHook(() =>
      useChat({ conversationId: 1, onStreamFinished: onFinished }),
    );

    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(makeSSEResponse([DELTA("a"), DONE])));

    await act(async () => {
      await result.current.send({ content: "x", model: "deepseek-flash", web_search: false });
    });

    expect(onFinished).toHaveBeenCalled();
  });

  it("stop() 后停止追加并标记已停止", async () => {
    const { result } = renderHook(() =>
      useChat({ conversationId: 1, onStreamFinished: vi.fn() }),
    );

    // 构造一个永不关闭、但能被 abort 打断的流：
    // 真实 fetch 在 abort 时会中止 body 流；mock 的 Response 不会自动这么做，
    // 所以这里显式让 cancel 传播到 read() 的 reject。
    const encoder = new TextEncoder();
    let push: (chunk: string) => void = () => {};
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        push = (chunk: string) => controller.enqueue(encoder.encode(chunk));
        push(DELTA("第一段"));
      },
    });

    const fetchMock = vi.fn().mockImplementation((_url: string, init: RequestInit) => {
      const signal = init?.signal as AbortSignal | undefined;
      const response = new Response(stream, {
        status: 200,
        headers: { "content-type": "text/event-stream" },
      });
      if (signal) {
        signal.addEventListener("abort", () => {
          // 模拟真实 fetch 行为：abort 后 body 流被取消
          stream
            .cancel()
            .catch(() => undefined);
        });
      }
      return Promise.resolve(response);
    });
    vi.stubGlobal("fetch", fetchMock);

    // 不 await：send 会一直等流，测试要在流进行中操作
    const sendPromise = result.current.send({
      content: "x",
      model: "deepseek-flash",
      web_search: false,
    });

    await waitFor(() => expect(result.current.streaming.active).toBe(true));
    await waitFor(() => expect(result.current.streaming.text).toBe("第一段"));

    act(() => result.current.stop());

    // 停止后继续推数据，应被忽略（流已 cancel，enqueue 会抛，忽略即可）
    try {
      try {
        push(DELTA("不该出现"));
      } catch {
        // 流已被取消，忽略
      }
    } catch {
      // 外层兜底
    }

    // 给 send 一个短窗口结束（abort 已触发，不再等待流关闭）
    await Promise.race([
      sendPromise.catch(() => undefined),
      new Promise((resolve) => setTimeout(resolve, 200)),
    ]);

    expect(result.current.streaming.stopped).toBe(true);
    expect(result.current.streaming.text).toBe("第一段");
  }, 5000);

  it("1 秒内 canSend 为 false，1 秒后恢复", async () => {
    vi.useFakeTimers();
    const { result } = renderHook(() =>
      useChat({ conversationId: 1, onStreamFinished: vi.fn() }),
    );

    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(makeSSEResponse([DONE])));

    await act(async () => {
      await result.current.send({ content: "x", model: "deepseek-flash", web_search: false });
    });

    expect(result.current.canSend).toBe(false);

    act(() => {
      vi.advanceTimersByTime(1000);
    });

    expect(result.current.canSend).toBe(true);
    vi.useRealTimers();
  });

  it("空或纯空白内容不发送请求", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() =>
      useChat({ conversationId: 1, onStreamFinished: vi.fn() }),
    );

    await act(async () => {
      await result.current.send({ content: "   ", model: "deepseek-flash", web_search: false });
      await result.current.send({ content: "", model: "deepseek-flash", web_search: false });
    });

    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("429 reason=quota 触发额度刷新并给出额度文案", async () => {
    const onFinished = vi.fn();
    const { result } = renderHook(() =>
      useChat({ conversationId: 1, onStreamFinished: onFinished }),
    );

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(429, { detail: "今日 Flash 额度已用完，明天 0 点重置", reason: "quota" }),
      ),
    );

    await act(async () => {
      await result.current.send({ content: "x", model: "deepseek-flash", web_search: false });
    });

    expect(result.current.error).toBe("今日 Flash 额度已用完，明天 0 点重置");
    // 调用方（ChatPage）会在 onStreamFinished 里刷新额度
    expect(onFinished).toHaveBeenCalled();
  });

  it("429 reason=debounce 只给轻提示", async () => {
    const { result } = renderHook(() =>
      useChat({ conversationId: 1, onStreamFinished: vi.fn() }),
    );

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(429, { detail: "操作太快，请稍后再试", reason: "debounce" }),
      ),
    );

    await act(async () => {
      await result.current.send({ content: "x", model: "deepseek-flash", web_search: false });
    });

    expect(result.current.error).toBe("操作太快，请稍后再试");
  });

  it("error 事件写入错误信息", async () => {
    const { result } = renderHook(() =>
      useChat({ conversationId: 1, onStreamFinished: vi.fn() }),
    );

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        makeSSEResponse([
          DELTA("部分"),
          `event: error\ndata: ${JSON.stringify({ message: "生成中断，请重新发送" })}\n\n`,
        ]),
      ),
    );

    await act(async () => {
      await result.current.send({ content: "x", model: "deepseek-flash", web_search: false });
    });

    await waitFor(() => expect(result.current.streaming.active).toBe(false));
    expect(result.current.error).toBe("生成中断，请重新发送");
    expect(result.current.streaming.text).toBe("部分");
  });

  it("clearError 清空错误", async () => {
    const { result } = renderHook(() =>
      useChat({ conversationId: 1, onStreamFinished: vi.fn() }),
    );

    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(500, { detail: "服务器错误" })));

    await act(async () => {
      await result.current.send({ content: "x", model: "deepseek-flash", web_search: false });
    });

    expect(result.current.error).toBe("服务器错误");
    act(() => result.current.clearError());
    expect(result.current.error).toBeNull();
  });
});
