import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

vi.mock("../api/auth", () => ({
  login: vi.fn(),
  register: vi.fn(),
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

import { login } from "../api/auth";
import type { ApiError } from "../api/client";
import LoginPage from "./LoginPage";

function renderPage() {
  return render(
    <MemoryRouter>
      <LoginPage />
    </MemoryRouter>,
  );
}

function makeApiError(message: string): ApiError {
  return Object.assign(new Error(message), { code: "UNAUTHORIZED" as const, status: 401 });
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("LoginPage", () => {
  it("空表单时登录按钮禁用", () => {
    renderPage();
    expect(screen.getByRole("button", { name: "登录" })).toBeDisabled();
  });

  it("提交 {email, password} 并调用 setUser", async () => {
    const user = userEvent.setup();
    vi.mocked(login).mockResolvedValue({
      id: 2,
      email: "a@b.c",
      display_name: "A",
    });

    renderPage();
    await user.type(screen.getByLabelText("邮箱"), "a@b.c");
    await user.type(screen.getByLabelText("密码"), "password123");
    await user.click(screen.getByRole("button", { name: "登录" }));

    await waitFor(() => expect(login).toHaveBeenCalledOnce());
    expect(login).toHaveBeenCalledWith("a@b.c", "password123");
    expect(setUser).toHaveBeenCalledWith({ id: 2, email: "a@b.c", display_name: "A" });
  });

  it("错误时显示后端文案", async () => {
    const user = userEvent.setup();
    vi.mocked(login).mockRejectedValue(makeApiError("邮箱或密码不正确"));

    renderPage();
    await user.type(screen.getByLabelText("邮箱"), "a@b.c");
    await user.type(screen.getByLabelText("密码"), "wrongpass");
    await user.click(screen.getByRole("button", { name: "登录" }));

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("邮箱或密码不正确"),
    );
  });

  it("提供去注册的链接", () => {
    renderPage();
    expect(screen.getByRole("link", { name: /用邀请码注册/ })).toHaveAttribute(
      "href",
      "/register",
    );
  });
});
