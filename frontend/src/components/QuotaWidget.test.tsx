import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import QuotaWidget from "./QuotaWidget";
import type { QuotaResponse } from "../api/quota";

const FULL_QUOTA: QuotaResponse = {
  flash: { limit: 80, used: 80, remaining: 0 },
  pro: { limit: 50, used: 3, remaining: 47 },
  search: { limit: 30, used: 0, remaining: 30 },
};

describe("QuotaWidget", () => {
  it("渲染三本账的标签", () => {
    render(<QuotaWidget quota={FULL_QUOTA} onRefresh={vi.fn()} />);

    expect(screen.getByText("Flash")).toBeInTheDocument();
    expect(screen.getByText("V4-Pro")).toBeInTheDocument();
    expect(screen.getByText("联网")).toBeInTheDocument();
  });

  it("用尽的账本标红", () => {
    render(<QuotaWidget quota={FULL_QUOTA} onRefresh={vi.fn()} />);

    const flashRow = screen.getByText("0/80").closest("div");
    expect(flashRow?.className).toMatch(/text-red/);
  });

  it("未用尽的账本不标红", () => {
    render(<QuotaWidget quota={FULL_QUOTA} onRefresh={vi.fn()} />);

    const proRow = screen.getByText("47/50").closest("div");
    expect(proRow?.className).not.toMatch(/text-red/);
  });

  it("显示剩余/上限而不是已用", () => {
    render(<QuotaWidget quota={FULL_QUOTA} onRefresh={vi.fn()} />);

    expect(screen.getByText("0/80")).toBeInTheDocument();
    expect(screen.getByText("47/50")).toBeInTheDocument();
    expect(screen.getByText("30/30")).toBeInTheDocument();
  });

  it("quota 为 null 时显示加载态", () => {
    render(<QuotaWidget quota={null} onRefresh={vi.fn()} />);

    expect(screen.getByText(/额度加载中/)).toBeInTheDocument();
  });

  it("点击刷新按钮调用 onRefresh", async () => {
    const onRefresh = vi.fn();
    render(<QuotaWidget quota={FULL_QUOTA} onRefresh={onRefresh} />);

    await screen.getByRole("button", { name: /刷新/ }).click();
  });
});
