import { describe, expect, it } from "vitest";

import { readSSE } from "./sse";

/** 用给定的字符串块构造一个 ReadableStream，模拟网络分片。 */
function makeStream(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
}

async function collect(stream: ReadableStream<Uint8Array>) {
  const events: { event: string; data: string }[] = [];
  for await (const ev of readSSE(stream)) events.push(ev);
  return events;
}

describe("readSSE", () => {
  it("解析单个完整事件", async () => {
    const events = await collect(makeStream(['event: delta\ndata: {"text":"你好"}\n\n']));

    expect(events).toEqual([{ event: "delta", data: '{"text":"你好"}' }]);
  });

  it("拼接被网络分片截断的事件（半包）", async () => {
    const events = await collect(
      makeStream(['event: delta\ndata: {"text":"你', '好"}\n\n']),
    );

    expect(events).toHaveLength(1);
    expect(events[0].event).toBe("delta");
    expect(events[0].data).toBe('{"text":"你好"}');
  });

  it("解析同一块中的多个事件", async () => {
    const events = await collect(
      makeStream(['event: delta\ndata: {}\n\nevent: done\ndata: {"usage":null}\n\n']),
    );

    expect(events.map((e) => e.event)).toEqual(["delta", "done"]);
  });

  it("支持多行 data（以换行拼接）", async () => {
    const events = await collect(
      makeStream(['event: delta\ndata: 第一行\ndata: 第二行\n\n']),
    );

    expect(events[0].data).toBe("第一行\n第二行");
  });

  it("兼容 CRLF 换行", async () => {
    const events = await collect(
      makeStream(['event: delta\r\ndata: {"text":"ok"}\r\n\r\n']),
    );

    expect(events).toEqual([{ event: "delta", data: '{"text":"ok"}' }]);
  });

  it("done 事件之后不再产出（停止读取）", async () => {
    const events = await collect(
      makeStream([
        'event: delta\ndata: {}\n\n',
        'event: done\ndata: {}\n\n',
        'event: delta\ndata: {"text":"不该出现"}\n\n',
      ]),
    );

    expect(events.map((e) => e.event)).toEqual(["delta", "done"]);
  });

  it("error 事件后也停止读取", async () => {
    const events = await collect(
      makeStream([
        'event: error\ndata: {"message":"生成中断，请重新发送"}\n\n',
        'event: delta\ndata: {"text":"不该出现"}\n\n',
      ]),
    );

    expect(events).toHaveLength(1);
    expect(events[0].event).toBe("error");
  });

  it("忽略没有 event 行的块", async () => {
    const events = await collect(makeStream(["data: 孤立数据\n\n", "event: delta\ndata: {}\n\n"]));

    expect(events).toHaveLength(1);
    expect(events[0].event).toBe("delta");
  });
});
