import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";

interface Props {
  role: "user" | "assistant";
  content: string;
  model?: string | null;
  webSearch?: boolean;
  isComplete?: boolean;
  streaming?: boolean;
}

export default function MessageBubble({
  role,
  content,
  model,
  webSearch = false,
  isComplete = true,
  streaming = false,
}: Props) {
  const isUser = role === "user";

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm ${
          isUser
            ? "bg-zinc-900 text-white"
            : "border border-zinc-200 bg-zinc-50 text-zinc-800"
        }`}
      >
        {!isUser && (model || webSearch) && (
          <div className="mb-1 flex items-center gap-2 text-[11px] text-zinc-400">
            {model && <span>{model}</span>}
            {webSearch && <span>🌐 联网</span>}
          </div>
        )}

        {isUser ? (
          <p className="whitespace-pre-wrap break-words">{content}</p>
        ) : (
          <div className="prose prose-sm max-w-none break-words [&_pre]:overflow-x-auto [&_pre]:rounded-lg [&_pre]:bg-zinc-900 [&_pre]:p-3 [&_pre]:text-zinc-100">
            <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeHighlight]}>
              {content}
            </ReactMarkdown>
          </div>
        )}

        {streaming && (
          <span aria-hidden="true" className="ml-0.5 inline-block animate-pulse">
            ▌
          </span>
        )}

        {!isUser && !isComplete && !streaming && (
          <p className="mt-1 text-[11px] text-amber-600">已停止生成</p>
        )}
      </div>
    </div>
  );
}
