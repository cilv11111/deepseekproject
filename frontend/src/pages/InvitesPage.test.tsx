import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

vi.mock("../api/invites", () => ({
  getInvites: vi.fn(),
  createInvite: vi.fn(),
}));

import { createInvite, getInvites } from "../api/invites";
import type { ApiError } from "../api/client";
import InvitesPage from "./InvitesPage";

function renderPage() {
  return render(
    <MemoryRouter>
      <InvitesPage />
    </MemoryRouter>,
  );
}

function quotaError(): ApiError {
  return Object.assign(new Error("今日邀请码生成次数已用完"), {
    code: "UNKNOWN" as const,
    status: 429,
  });
}

beforeEach(() => {
  vi.mocked(getInvites).mockReset();
  vi.mocked(createInvite).mockReset();
  vi.mocked(getInvites).mockResolvedValue([]);
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("InvitesPage", () => {
  it("展示标题与说明", () => {
    renderPage();

    expect(screen.getByRole("heading", { name: "邀请朋友" })).toBeInTheDocument();
    expect(screen.getByText(/每天可以生成 3 个邀请码/)).toBeInTheDocument();
  });

  it("空状态显示提示", async () => {
    renderPage();

    await waitFor(() =>
      expect(screen.getByText("还没有生成过邀请码")).toBeInTheDocument(),
    );
  });

  it("生成后列表追加新码", async () => {
    const user = userEvent.setup();
    vi.mocked(createInvite).mockResolvedValue({ code: "NEWCODE12345" });

    renderPage();
    await waitFor(() => expect(getInvites).toHaveBeenCalledOnce());

    await user.click(screen.getByRole("button", { name: /生成邀请码/ }));

    await waitFor(() => expect(screen.getByText("NEWCODE12345")).toBeInTheDocument());
    expect(createInvite).toHaveBeenCalledOnce();
  });

  it("未使用的码显示「未使用」", async () => {
    vi.mocked(getInvites).mockResolvedValue([
      {
        code: "UNUSED123456",
        used_by_display_name: null,
        used_at: null,
        created_at: "2026-12-21T10:00:00",
      },
    ]);

    renderPage();

    await waitFor(() => expect(screen.getByText("UNUSED123456")).toBeInTheDocument());
    expect(screen.getByText("未使用")).toBeInTheDocument();
  });

  it("已使用的码显示使用者昵称", async () => {
    vi.mocked(getInvites).mockResolvedValue([
      {
        code: "USEDCODE1234",
        used_by_display_name: "小王",
        used_at: "2026-12-21T11:00:00",
        created_at: "2026-12-21T10:00:00",
      },
    ]);

    renderPage();

    await waitFor(() => expect(screen.getByText("已被 小王 使用")).toBeInTheDocument());
  });

  it("429 时显示今日名额已用完", async () => {
    const user = userEvent.setup();
    vi.mocked(createInvite).mockRejectedValue(quotaError());

    renderPage();
    await waitFor(() => expect(getInvites).toHaveBeenCalledOnce());

    await user.click(screen.getByRole("button", { name: /生成邀请码/ }));

    await waitFor(() => expect(screen.getByText("今日名额已用完")).toBeInTheDocument());
    // 不得使用全屏错误条
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("复制按钮把码写入剪贴板并短暂显示已复制", async () => {
    const user = userEvent.setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });

    vi.mocked(getInvites).mockResolvedValue([
      {
        code: "COPYME123456",
        used_by_display_name: null,
        used_at: null,
        created_at: "2026-12-21T10:00:00",
      },
    ]);

    renderPage();
    await waitFor(() => expect(screen.getByText("COPYME123456")).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: /复制/ }));

    expect(writeText).toHaveBeenCalledWith("COPYME123456");
    await waitFor(() => expect(screen.getByText("已复制")).toBeInTheDocument());
  });

  it("剪贴板不可用时降级提示手动复制", async () => {
    const user = userEvent.setup();
    Object.defineProperty(navigator, "clipboard", {
      value: undefined,
      configurable: true,
    });

    vi.mocked(getInvites).mockResolvedValue([
      {
        code: "MANUAL123456",
        used_by_display_name: null,
        used_at: null,
        created_at: "2026-12-21T10:00:00",
      },
    ]);

    renderPage();
    await waitFor(() => expect(screen.getByText("MANUAL123456")).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: /复制/ }));

    await waitFor(() => expect(screen.getByText("请手动复制")).toBeInTheDocument());
  });

  it("有返回对话页的链接", () => {
    renderPage();

    expect(screen.getByRole("link", { name: /返回对话/ })).toHaveAttribute("href", "/");
  });
});
