import { Link } from "react-router-dom";

import type { ConversationSummary } from "../api/conversations";
import type { QuotaResponse } from "../api/quota";
import QuotaWidget from "./QuotaWidget";

interface Props {
  items: ConversationSummary[];
  currentId: number | null;
  quota: QuotaResponse | null;
  onSelect: (id: number) => void;
  onCreate: () => void;
  onDelete: (id: number) => void;
  onRefreshQuota?: () => void;
}

export default function Sidebar({
  items,
  currentId,
  quota,
  onSelect,
  onCreate,
  onDelete,
  onRefreshQuota = () => {},
}: Props) {
  return (
    <aside className="flex h-screen w-64 shrink-0 flex-col border-r border-zinc-200 bg-zinc-50">
      <div className="p-3">
        <button
          type="button"
          onClick={onCreate}
          className="w-full rounded-lg bg-zinc-900 py-2 text-sm font-medium text-white hover:bg-zinc-700"
        >
          新建对话
        </button>
      </div>

      <div className="px-2">
        <QuotaWidget quota={quota} onRefresh={onRefreshQuota} />
      </div>

      <div className="mt-3 flex-1 overflow-y-auto px-2">
        {items.length === 0 ? (
          <p className="px-2 py-4 text-xs text-zinc-400">还没有对话，点上面新建一个。</p>
        ) : (
          <ul className="space-y-0.5">
            {items.map((item) => {
              const active = item.id === currentId;
              return (
                <li
                  key={item.id}
                  className={`group flex items-center rounded-md ${
                    active
                      ? "bg-zinc-200 font-medium text-zinc-900"
                      : "text-zinc-600 hover:bg-zinc-100"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => onSelect(item.id)}
                    className="min-w-0 flex-1 truncate px-2 py-1.5 text-left text-sm"
                  >
                    {item.title}
                  </button>
                  <button
                    type="button"
                    aria-label={`删除 ${item.title}`}
                    onClick={() => onDelete(item.id)}
                    className="mr-1 shrink-0 rounded p-0.5 text-xs text-zinc-400 opacity-0 hover:text-red-500 group-hover:opacity-100"
                  >
                    ×
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <div className="border-t border-zinc-200 p-3">
        <Link to="/invites" className="text-xs text-zinc-500 underline hover:text-zinc-800">
          邀请朋友
        </Link>
      </div>
    </aside>
  );
}
