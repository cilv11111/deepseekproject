import { useEffect, useRef } from "react";

import MessageBubble from "./MessageBubble";
import type { Message } from "../api/conversations";

interface Props {
  messages: Message[];
  streaming: { active: boolean; text: string; stopped: boolean };
  streamingModel: string;
  streamingWebSearch: boolean;
}

export default function MessageList({
  messages,
  streaming,
  streamingModel,
  streamingWebSearch,
}: Props) {
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, streaming.text]);

  return (
    <div className="flex-1 overflow-y-auto px-6 py-4">
      {messages.length === 0 && !streaming.active && (
        <p className="text-center text-sm text-zinc-400">还没有消息，发送一条试试</p>
      )}

      <div className="mx-auto max-w-3xl space-y-3">
        {messages.map((m) => (
          <MessageBubble
            key={m.id}
            role={m.role}
            content={m.content}
            model={m.model}
            webSearch={m.web_search}
            isComplete={m.is_complete}
          />
        ))}

        {streaming.active && (
          <MessageBubble
            role="assistant"
            content={streaming.text}
            model={streamingModel}
            webSearch={streamingWebSearch}
            streaming
          />
        )}

        {!streaming.active && streaming.stopped && (
          <MessageBubble
            role="assistant"
            content={streaming.text}
            model={streamingModel}
            webSearch={streamingWebSearch}
            isComplete={false}
          />
        )}
      </div>

      <div ref={bottomRef} />
    </div>
  );
}
