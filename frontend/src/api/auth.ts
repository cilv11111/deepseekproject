import { api } from "./client";

export interface User {
  id: number;
  email: string;
  display_name: string;
}

export interface RegisterPayload {
  email: string;
  password: string;
  display_name: string;
  invite_code: string;
}

/** 登录/注册请求不应触发「401 跳登录」——它们本身就是未登录状态。 */
const SKIP_REDIRECT = { headers: { "X-Skip-Auth-Redirect": "1" } };

export async function login(email: string, password: string): Promise<User> {
  const res = await api.post<User>("/api/auth/login", { email, password }, SKIP_REDIRECT);
  return res.data;
}

export async function register(payload: RegisterPayload): Promise<User> {
  const res = await api.post<User>("/api/auth/register", payload, SKIP_REDIRECT);
  return res.data;
}

export async function logout(): Promise<void> {
  await api.post("/api/auth/logout");
}

export async function me(): Promise<User> {
  const res = await api.get<User>("/api/auth/me", SKIP_REDIRECT);
  return res.data;
}
