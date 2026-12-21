import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

import Sidebar from "./Sidebar";
import type { QuotaResponse } from "../api/quota";

const QUOTA: QuotaResponse = {
  flash: { limit: 80, used: 5, remaining: 75 },
  pro: { limit: 50, used: 0, remaining: 50 },
  search: { limit: 30, used: 0, remaining: 30 },
};

const ITEMS = [
  { id: 1, title: "第一个对话", updated_at: "2026-12-21T10:00:00" },
  { id: 2, title: "第二个对话", updated_at: "2026-12-21T09:00:00" },
];

function renderSidebar(overrides: Partial<Parameters<typeof Sidebar>[0]> = {}) {
  const props = {
    items: ITEMS,
    currentId: 1,
    quota: QUOTA,
    onSelect: vi.fn(),
    onCreate: vi.fn(),
    onDelete: vi.fn(),
    onNewChat: vi.fn(),
    ...overrides,
  };
  render(
    <MemoryRouter>
      <Sidebar {...props} />
    </MemoryRouter>,
  );
  return props;
}

describe("Sidebar", () => {
  it("渲染对话列表", () => {
    renderSidebar();

    expect(screen.getByText("第一个对话")).toBeInTheDocument();
    expect(screen.getByText("第二个对话")).toBeInTheDocument();
  });

  it("当前对话高亮", () => {
    renderSidebar();
    const current = screen.getByText("第一个对话").closest("li");
    expect(current?.className).toMatch(/bg-zinc-/);
  });

  it("点击对话触发 onSelect", async () => {
    const user = userEvent.setup();
    const props = renderSidebar();

    await user.click(screen.getByText("第二个对话"));

    expect(props.onSelect).toHaveBeenCalledWith(2);
  });

  it("点击删除触发 onDelete 且不触发 onSelect", async () => {
    const user = userEvent.setup();
    const props = renderSidebar();

    const deleteButtons = screen.getAllByRole("button", { name: /删除/ });
    await user.click(deleteButtons[1]);

    expect(props.onDelete).toHaveBeenCalledWith(2);
    expect(props.onSelect).not.toHaveBeenCalledWith(2);
  });

  it("点击新建对话触发 onCreate", async () => {
    const user = userEvent.setup();
    const props = renderSidebar();

    await user.click(screen.getByRole("button", { name: /新建对话/ }));

    expect(props.onCreate).toHaveBeenCalledOnce();
  });

  it("有邀请朋友链接到 /invites", () => {
    renderSidebar();

    expect(screen.getByRole("link", { name: /邀请朋友/ })).toHaveAttribute(
      "href",
      "/invites",
    );
  });

  it("空列表时显示提示", () => {
    renderSidebar({ items: [] });

    expect(screen.getByText(/还没有对话/)).toBeInTheDocument();
  });
});
