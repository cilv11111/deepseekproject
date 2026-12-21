import { describe, expect, it } from "vitest";

import { normalizeError } from "./client";

describe("normalizeError", () => {
  it("uses backend detail", () => {
    const e = normalizeError({
      response: { status: 400, data: { detail: "邀请码无效或已被使用" } },
    });
    expect(e.message).toBe("邀请码无效或已被使用");
    expect(e.status).toBe(400);
  });

  it("marks 429 quota and preserves detail", () => {
    const e = normalizeError({
      response: { status: 429, data: { detail: "额度已用完", reason: "quota" } },
    });
    expect(e.status).toBe(429);
    expect(e.code).toBe("QUOTA");
    expect(e.message).toBe("额度已用完");
    expect(e.reason).toBe("quota");
  });

  it("marks 429 debounce with reason", () => {
    const e = normalizeError({
      response: { status: 429, data: { detail: "操作太快，请稍后再试", reason: "debounce" } },
    });
    expect(e.code).toBe("QUOTA");
    expect(e.reason).toBe("debounce");
  });

  it("marks 401 unauthorized", () => {
    const e = normalizeError({
      response: { status: 401, data: { detail: "请先登录" } },
    });
    expect(e.code).toBe("UNAUTHORIZED");
    expect(e.status).toBe(401);
    expect(e.message).toBe("请先登录");
  });

  it("marks network when no response", () => {
    const e = normalizeError({ request: {} });
    expect(e.code).toBe("NETWORK");
    expect(e.message).toBe("网络连接失败，请稍后重试");
  });

  it("falls back to error message for unknown errors", () => {
    const e = normalizeError(new Error("boom"));
    expect(e.code).toBe("UNKNOWN");
    expect(e.message).toBe("boom");
  });

  it("handles non-string detail (validation array)", () => {
    const e = normalizeError({
      response: { status: 422, data: { detail: [{ msg: "值不能为空" }] } },
    });
    expect(e.status).toBe(422);
    expect(typeof e.message).toBe("string");
    expect(e.message.length).toBeGreaterThan(0);
  });
});
