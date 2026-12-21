export interface SSEEvent {
  event: string;
  data: string;
}

const TERMINAL_EVENTS = new Set(["done", "error"]);

/**
 * 解析 SSE 字节流。
 *
 * 必须按空行切分事件块并累积缓冲：网络可能把任意位置截断，
 * 半包否则会被解析成残缺事件。
 * `done` / `error` 为终止事件，收到后立即停止读取。
 */
export async function* readSSE(
  body: ReadableStream<Uint8Array>,
): AsyncGenerator<SSEEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");

      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const block = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);

        const event = parseBlock(block);
        if (event) {
          yield event;
          if (TERMINAL_EVENTS.has(event.event)) {
            await reader.cancel();
            return;
          }
        }

        boundary = buffer.indexOf("\n\n");
      }
    }
  } finally {
    reader.releaseLock();
  }
}

function parseBlock(block: string): SSEEvent | null {
  let event = "";
  const dataLines: string[] = [];

  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) {
      event = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trim());
    }
  }

  if (!event) return null;
  return { event, data: dataLines.join("\n") };
}
