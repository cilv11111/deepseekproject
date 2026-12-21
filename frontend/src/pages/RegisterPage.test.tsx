import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

vi.mock("../api/auth", () => ({
  register: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  me: vi.fn(),
}));

const setUser = vi.fn();

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({ user: null, loading: false, setUser }),
}));

vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual<typeof import("react-router-dom")>("react-router-dom");
  return { ...actual, useNavigate: () => vi.fn() };
});

import { register } from "../api/auth";
import type { ApiError } from "../api/client";
import RegisterPage from "./RegisterPage";

function renderPage() {
  return render(
    <MemoryRouter>
      <RegisterPage />
    </MemoryRouter>,
  );
}

function makeApiError(message: string): ApiError {
  return Object.assign(new Error(message), { code: "UNKNOWN" as const });
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("RegisterPage", () => {
  it("不上填任何字段时注册按钮禁用", () => {
    renderPage();

    const button = screen.getByRole("button", { name: "注册" });
    expect(button).toBeDisabled();
  });

  it("提交成功后调用 setUser", async () => {
    const user = userEvent.setup();
    vi.mocked(register).mockResolvedValue({
      id: 1,
      email: "new@example.com",
      display_name: "小明",
    });

    renderPage();
    await user.type(screen.getByLabelText("邮箱"), "new@example.com");
    await user.type(screen.getByLabelText("昵称"), "小明");
    await user.type(screen.getByLabelText("密码"), "password123");
    await user.type(screen.getByLabelText("邀请码"), "ABCD1234EFGH");
    await user.click(screen.getByRole("button", { name: "注册" }));

    await waitFor(() => expect(register).toHaveBeenCalledOnce());
    expect(register).toHaveBeenCalledWith({
      email: "new@example.com",
      password: "password123",
      display_name: "小明",
      invite_code: "ABCD1234EFGH",
    });
    expect(setUser).toHaveBeenCalledWith({ id: 1, email: "new@example.com", display_name: "小明" });
  });

  it("展示后端错误文案", async () => {
    const user = userEvent.setup();
    vi.mocked(register).mockRejectedValue(makeApiError("邀请码无效或已被使用"));

    renderPage();
    await user.type(screen.getByLabelText("邮箱"), "new@example.com");
    await user.type(screen.getByLabelText("昵称"), "小明");
    await user.type(screen.getByLabelText("密码"), "password123");
    await user.type(screen.getByLabelText("邀请码"), "BADCODE");
    await user.click(screen.getByRole("button", { name: "注册" }));

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("邀请码无效或已被使用"),
    );
  });

  it("密码不足 8 位时按钮禁用", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.type(screen.getByLabelText("邮箱"), "a@b.c");
    await user.type(screen.getByLabelText("昵称"), "A");
    await user.type(screen.getByLabelText("密码"), "short");
    await user.type(screen.getByLabelText("邀请码"), "CODE");

    expect(screen.getByRole("button", { name: "注册" })).toBeDisabled();
  });

  it("显示邀请码说明", () => {
    renderPage();
    expect(screen.getByText(/每人每天能生成 3 个/)).toBeInTheDocument();
  });

  it("提供去登录的链接", () => {
    renderPage();
    expect(screen.getByRole("link", { name: /去登录/ })).toHaveAttribute("href", "/login");
  });
});
