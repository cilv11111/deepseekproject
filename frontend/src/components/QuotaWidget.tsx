import type { QuotaResponse } from "../api/quota";

interface Props {
  quota: QuotaResponse | null;
  onRefresh: () => void;
}

const LABELS: { key: keyof QuotaResponse; label: string }[] = [
  { key: "flash", label: "Flash" },
  { key: "pro", label: "V4-Pro" },
  { key: "search", label: "联网" },
];

export default function QuotaWidget({ quota, onRefresh }: Props) {
  if (!quota) {
    return (
      <div className="px-3 py-2 text-xs text-zinc-400">额度加载中…</div>
    );
  }

  return (
    <div className="rounded-lg border border-zinc-200 px-3 py-2">
      <div className="mb-1 flex items-center justify-between">
        <span className="text-xs font-medium text-zinc-500">今日额度</span>
        <button
          type="button"
          onClick={onRefresh}
          className="text-xs text-zinc-400 hover:text-zinc-700"
        >
          刷新
        </button>
      </div>

      <div className="space-y-1">
        {LABELS.map(({ key, label }) => {
          const book = quota[key];
          const exhausted = book.remaining === 0;
          return (
            <div
              key={key}
              className={`flex items-center justify-between text-xs ${
                exhausted ? "text-red-500" : "text-zinc-600"
              }`}
            >
              <span>{label}</span>
              <span>
                {book.remaining}/{book.limit}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
