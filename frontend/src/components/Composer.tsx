import { useState } from "react";

import { MODELS, FLASH_MODEL, supportsWebSearch } from "../lib/models";

interface Props {
  onSend: (payload: { content: string; model: string; web_search: boolean }) => void;
  onStop: () => void;
  busy: boolean;
  canSend: boolean;
  disabled?: boolean;
}

const MODEL_STORAGE_KEY = "preferred-model";
const WEB_SEARCH_STORAGE_KEY = "web-search-enabled";

function readModel(): string {
  const saved = localStorage.getItem(MODEL_STORAGE_KEY);
  return saved && MODELS.includes(saved) ? saved : FLASH_MODEL;
}

function readWebSearch(): boolean {
  return localStorage.getItem(WEB_SEARCH_STORAGE_KEY) === "1";
}

export default function Composer({ onSend, onStop, busy, canSend, disabled = false }: Props) {
  const [content, setContent] = useState("");
  const [model, setModel] = useState<string>(readModel);
  const [webSearch, setWebSearch] = useState<boolean>(readWebSearch);

  // v4-pro 不支持联网工具（DeepSeek 服务端限制），选中时强制关闭
  const webSearchAvailable = supportsWebSearch(model);
  const effectiveWebSearch = webSearch && webSearchAvailable;

  const canSubmit = content.trim().length > 0 && canSend && !busy && !disabled;

  function handleSubmit() {
    if (!canSubmit) return;
    onSend({ content, model, web_search: effectiveWebSearch });
    setContent("");
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  }

  function handleModelChange(value: string) {
    setModel(value);
    localStorage.setItem(MODEL_STORAGE_KEY, value);
  }

  function handleWebSearchToggle() {
    const next = !webSearch;
    setWebSearch(next);
    localStorage.setItem(WEB_SEARCH_STORAGE_KEY, next ? "1" : "0");
  }

  return (
    <div className="border-t border-zinc-200 px-6 py-3">
      <div className="mx-auto max-w-3xl">
        <div className="mb-2 flex items-center gap-3 text-xs text-zinc-600">
          <select
            aria-label="模型"
            value={model}
            onChange={(e) => handleModelChange(e.target.value)}
            disabled={busy}
            className="rounded-md border border-zinc-300 bg-white px-2 py-1"
          >
            {MODELS.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>

          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={effectiveWebSearch}
              onChange={handleWebSearchToggle}
              disabled={busy || !webSearchAvailable}
            />
            联网搜索
          </label>

          {!webSearchAvailable && (
            <span className="text-[11px] text-amber-600">
              v4-pro 不支持联网，请改用 deepseek-flash
            </span>
          )}
        </div>

        <div className="flex items-end gap-2">
          <textarea
            aria-label="消息内容"
            value={content}
            onChange={(e) => setContent(e.target.value)}
            onKeyDown={handleKeyDown}
            rows={2}
            placeholder="输入消息，Enter 发送，Shift+Enter 换行"
            disabled={disabled}
            className="max-h-40 min-h-[2.75rem] flex-1 resize-none rounded-lg border border-zinc-300 px-3 py-2 text-sm outline-none focus:border-zinc-500 disabled:bg-zinc-100"
          />

          {busy ? (
            <button
              type="button"
              onClick={onStop}
              className="h-11 shrink-0 rounded-lg bg-red-600 px-4 text-sm font-medium text-white hover:bg-red-700"
            >
              停止
            </button>
          ) : (
            <button
              type="button"
              onClick={handleSubmit}
              disabled={!canSubmit}
              className="h-11 shrink-0 rounded-lg bg-zinc-900 px-4 text-sm font-medium text-white disabled:cursor-not-allowed disabled:opacity-40"
            >
              发送
            </button>
          )}
        </div>

        {!canSend && (
          <p className="mt-1 text-[11px] text-zinc-400">
            {busy ? "生成中，可点「停止」中断" : "稍等一下，1 秒内只能发送一条"}
          </p>
        )}
      </div>
    </div>
  );
}
