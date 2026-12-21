import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { register } from "../api/auth";
import { normalizeError } from "../api/client";
import { useAuth } from "../auth/AuthContext";

export default function RegisterPage() {
  const navigate = useNavigate();
  const { setUser } = useAuth();

  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const fieldsFilled =
    email.trim().length > 0 &&
    displayName.trim().length > 0 &&
    inviteCode.trim().length > 0;
  const passwordLongEnough = password.length >= 8;
  const canSubmit = fieldsFilled && passwordLongEnough && !submitting;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;

    setSubmitting(true);
    setError(null);
    try {
      const user = await register({
        email: email.trim(),
        password,
        display_name: displayName.trim(),
        invite_code: inviteCode.trim(),
      });
      setUser(user);
      navigate("/");
    } catch (err) {
      setError(normalizeError(err).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-zinc-50 px-4">
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-sm rounded-xl border border-zinc-200 bg-white p-8 shadow-sm"
      >
        <h1 className="mb-6 text-xl font-semibold text-zinc-900">注册</h1>

        {error && (
          <div
            role="alert"
            className="mb-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700"
          >
            {error}
          </div>
        )}

        <label className="mb-4 block">
          <span className="mb-1 block text-sm text-zinc-600">邮箱</span>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="email"
            className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm outline-none focus:border-zinc-500"
          />
        </label>

        <label className="mb-4 block">
          <span className="mb-1 block text-sm text-zinc-600">昵称</span>
          <input
            type="text"
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            autoComplete="nickname"
            className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm outline-none focus:border-zinc-500"
          />
        </label>

        <label className="mb-4 block">
          <span className="mb-1 block text-sm text-zinc-600">密码</span>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
            className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm outline-none focus:border-zinc-500"
          />
          {password.length > 0 && !passwordLongEnough && (
            <span className="mt-1 block text-xs text-red-600">密码至少 8 位</span>
          )}
        </label>

        <label className="mb-2 block">
          <span className="mb-1 block text-sm text-zinc-600">邀请码</span>
          <input
            type="text"
            value={inviteCode}
            onChange={(e) => setInviteCode(e.target.value)}
            className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm outline-none focus:border-zinc-500"
          />
        </label>
        <p className="mb-6 text-xs text-zinc-500">
          邀请码可以问朋友要，每人每天能生成 3 个。
        </p>

        <button
          type="submit"
          disabled={!canSubmit}
          className="w-full rounded-lg bg-zinc-900 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:opacity-40"
        >
          {submitting ? "注册中…" : "注册"}
        </button>

        <p className="mt-6 text-center text-sm text-zinc-500">
          已有账号？
          <Link to="/login" className="ml-1 text-zinc-900 underline">
            去登录
          </Link>
        </p>
      </form>
    </div>
  );
}
