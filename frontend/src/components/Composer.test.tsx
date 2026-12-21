import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import Composer from "./Composer";
import { FLASH_MODEL, PRO_MODEL } from "../lib/models";

function renderComposer(overrides: Partial<Parameters<typeof Composer>[0]> = {}) {
  const props = {
    onSend: vi.fn(),
    onStop: vi.fn(),
    busy: false,
    canSend: true,
    ...overrides,
  };
  render(<Composer {...props} />);
  return props;
}

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Composer", () => {
  it("空内容时发送按钮禁用", () => {
    renderComposer();
    expect(screen.getByRole("button", { name: "发送" })).toBeDisabled();
  });

  it("输入内容后可发送，Enter 触发 onSend", async () => {
    const user = userEvent.setup();
    const props = renderComposer();

    await user.type(screen.getByLabelText("消息内容"), "你好{Enter}");

    expect(props.onSend).toHaveBeenCalledWith({
      content: "你好",
      model: FLASH_MODEL,
      web_search: false,
    });
  });

  it("Shift+Enter 换行不发送", async () => {
    const user = userEvent.setup();
    const props = renderComposer();

    await user.type(screen.getByLabelText("消息内容"), "第一行{Shift>}{Enter}{/Shift}第二行");

    expect(props.onSend).not.toHaveBeenCalled();
    expect((screen.getByLabelText("消息内容") as HTMLTextAreaElement).value).toBe(
      "第一行\n第二行",
    );
  });

  it("busy 时显示停止按钮并触发 onStop", async () => {
    const user = userEvent.setup();
    const props = renderComposer({ busy: true, canSend: false });

    await user.click(screen.getByRole("button", { name: "停止" }));

    expect(props.onStop).toHaveBeenCalled();
  });

  it("canSend 为 false 时显示等待提示", () => {
    renderComposer({ canSend: false });
    expect(screen.getByText(/1 秒内只能发送一条/)).toBeInTheDocument();
  });

  it("切换到 v4-pro 时禁用联网开关并说明原因", async () => {
    const user = userEvent.setup();
    renderComposer();

    await user.selectOptions(screen.getByLabelText("模型"), PRO_MODEL);

    const checkbox = screen.getByRole("checkbox") as HTMLInputElement;
    expect(checkbox).toBeDisabled();
    expect(checkbox.checked).toBe(false);
    expect(screen.getByText(/v4-pro 不支持联网/)).toBeInTheDocument();
  });

  it("切回 flash 时联网开关恢复可用", async () => {
    const user = userEvent.setup();
    renderComposer();

    await user.selectOptions(screen.getByLabelText("模型"), PRO_MODEL);
    await user.selectOptions(screen.getByLabelText("模型"), FLASH_MODEL);

    expect((screen.getByRole("checkbox") as HTMLInputElement).disabled).toBe(false);
  });

  it("从 v4-pro 切回 flash 时，之前勾选的联网保持关闭", async () => {
    const user = userEvent.setup();
    renderComposer();

    // 先在 flash 下开启联网
    await user.click(screen.getByRole("checkbox"));
    expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(true);

    // 切到 v4-pro：联网被强制关闭
    await user.selectOptions(screen.getByLabelText("模型"), PRO_MODEL);
    expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
  });

  it("v4-pro 下发送的请求 web_search 恒为 false", async () => {
    const user = userEvent.setup();
    const props = renderComposer();

    await user.selectOptions(screen.getByLabelText("模型"), PRO_MODEL);
    await user.type(screen.getByLabelText("消息内容"), "你好{Enter}");

    expect(props.onSend).toHaveBeenCalledWith({
      content: "你好",
      model: PRO_MODEL,
      web_search: false,
    });
  });

  it("模型选择持久化到 localStorage", async () => {
    const user = userEvent.setup();
    renderComposer();

    await user.selectOptions(screen.getByLabelText("模型"), PRO_MODEL);

    expect(localStorage.getItem("preferred-model")).toBe(PRO_MODEL);
  });
});
