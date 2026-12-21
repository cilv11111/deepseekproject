import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { createInvite, getInvites, type Invite } from "../api/invites";

const DAILY_LIMIT = 3;
const COPY_HINT_MS = 1500;

function formatTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("zh-CN", { hour12: false });
}

export default function InvitesPage() {
  const [invites, setInvites] = useState<Invite[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [limitReached, setLimitReached] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getInvites()
      .then((list) => {
        if (!cancelled) setInvites(list);
      })
      .catch((err: Error) => {
        if (!cancelled) setLoadError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  function flashNotice(text: string) {
    setNotice(text);
    setTimeout(() => setNotice(null), COPY_HINT_MS);
  }

  async function handleGenerate() {
    if (creating || limitReached) return;
    setCreating(true);
    setLoadError(null);
    try {
      const created = await createInvite();
      setInvites((prev) => [
        {
          code: created.code,
          used_by_display_name: null,
          used_at: null,
          created_at: new Date().toISOString(),
        },
        ...prev,
      ]);
    } catch (err) {
      // api 层已经把 axios 错误归一化成 ApiError（带 status），
      // 再调 normalizeError 会丢失 status（它只认 err.response.status）。
      const apiErr = err as { status?: number; message?: string };
      if (apiErr.status === 429) {
        setLimitReached(true);
      } else {
        setLoadError(apiErr.message ?? "生成失败");
      }
    } finally {
      setCreating(false);
    }
  }

  async function handleCopy(code: string) {
    if (!navigator.clipboard?.writeText) {
      flashNotice("请手动复制");
      return;
    }
    try {
      await navigator.clipboard.writeText(code);
      flashNotice("已复制");
    } catch {
      flashNotice("请手动复制");
    }
  }

  return (
    <div className="min-h-screen bg-zinc-50 px-4 py-10">
      <div className="mx-auto w-full max-w-2xl">
        <div className="mb-6 flex items-center justify-between">
          <h1 className="text-xl font-semibold text-zinc-900">邀请朋友</h1>
          <Link to="/" className="text-sm text-zinc-500 underline hover:text-zinc-800">
            返回对话
          </Link>
        </div>

        <section className="rounded-xl border border-zinc-200 bg-white p-6">
          <p className="text-sm text-zinc-600">
            你每天可以生成 3 个邀请码，每个只能用一次。
          </p>

          <div className="mt-4 flex items-center gap-3">
            <button
              type="button"
              onClick={handleGenerate}
              disabled={creating || limitReached}
              className="rounded-lg bg-zinc-900 px-4 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:opacity-40"
            >
              {creating ? "生成中…" : "生成邀请码"}
            </button>

            {limitReached && (
              <span className="text-sm text-red-600">今日名额已用完</span>
            )}
            {notice && !limitReached && (
              <span className="text-sm text-emerald-600">{notice}</span>
            )}
          </div>

          {loadError && (
            <p className="mt-3 text-sm text-red-600">{loadError}</p>
          )}
        </section>

        <section className="mt-6">
          {loading ? (
            <p className="text-sm text-zinc-400">加载中…</p>
          ) : invites.length === 0 ? (
            <p className="text-sm text-zinc-400">还没有生成过邀请码</p>
          ) : (
            <ul className="space-y-2">
              {invites.map((invite) => (
                <li
                  key={invite.code}
                  className="flex items-center justify-between rounded-lg border border-zinc-200 bg-white px-4 py-3"
                >
                  <div className="min-w-0">
                    <p className="font-mono text-sm tracking-wide text-zinc-900">
                      {invite.code}
                    </p>
                    <p className="mt-1 text-xs text-zinc-500">
                      <span>
                        {invite.used_by_display_name
                          ? `已被 ${invite.used_by_display_name} 使用`
                          : "未使用"}
                      </span>
                      <span className="mx-2">·</span>
                      <span>{formatTime(invite.created_at)}</span>
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={() => handleCopy(invite.code)}
                    className="ml-4 shrink-0 rounded-md border border-zinc-300 px-3 py-1 text-xs text-zinc-600 hover:bg-zinc-100"
                  >
                    复制
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <p className="mt-6 text-xs text-zinc-400">
          每人每天最多生成 {DAILY_LIMIT} 个，超出后次日 0 点重置。
        </p>
      </div>
    </div>
  );
}
