import axios, { type AxiosError } from "axios";

export type ApiErrorCode = "UNAUTHORIZED" | "QUOTA" | "NETWORK" | "UNKNOWN";

export interface ApiError extends Error {
  status?: number;
  code: ApiErrorCode;
  /** 仅 429 时存在：区分额度耗尽与防抖 */
  reason?: "quota" | "debounce";
}

const NETWORK_MESSAGE = "网络连接失败，请稍后重试";

interface ErrorBody {
  detail?: unknown;
  reason?: unknown;
}

function extractDetail(data: unknown): string | null {
  if (!data || typeof data !== "object") return null;
  const body = data as ErrorBody;
  const detail = body.detail;
  if (typeof detail === "string" && detail.length > 0) return detail;
  // Pydantic 校验错误是数组，取其第一条 msg
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0];
    if (first && typeof first === "object" && "msg" in first) {
      const msg = (first as { msg?: unknown }).msg;
      if (typeof msg === "string") return msg;
    }
    return "请求参数有误";
  }
  return null;
}

function extractReason(data: unknown): "quota" | "debounce" | undefined {
  if (!data || typeof data !== "object") return undefined;
  const reason = (data as ErrorBody).reason;
  return reason === "quota" || reason === "debounce" ? reason : undefined;
}

/** 把 axios / 原生错误统一成带中文文案的 ApiError。 */
export function normalizeError(err: unknown): ApiError {
  const axiosErr = err as AxiosError<ErrorBody>;

  if (axiosErr?.response) {
    const status = axiosErr.response.status;
    const detail = extractDetail(axiosErr.response.data);
    const reason = extractReason(axiosErr.response.data);
    const message =
      detail ?? axiosErr.message ?? `请求失败（${status}）`;

    let code: ApiErrorCode = "UNKNOWN";
    if (status === 401) code = "UNAUTHORIZED";
    else if (status === 429) code = "QUOTA";

    return Object.assign(new Error(message), { status, code, reason });
  }

  if (axiosErr?.request) {
    return Object.assign(new Error(NETWORK_MESSAGE), { code: "NETWORK" as const });
  }

  const fallback = err instanceof Error ? err.message : "未知错误";
  return Object.assign(new Error(fallback), { code: "UNKNOWN" as const });
}

export const api = axios.create({
  baseURL: "",
  withCredentials: true,
  timeout: 15000,
});

let unauthorizedHandler: () => void = () => {};

export function setUnauthorizedHandler(fn: () => void): void {
  unauthorizedHandler = fn;
}

const SKIP_HEADER = "X-Skip-Auth-Redirect";
let handlingUnauthorized = false;

api.interceptors.response.use(
  (response) => response,
  (err: AxiosError<ErrorBody>) => {
    const skip =
      (err.config?.headers as Record<string, unknown> | undefined)?.[SKIP_HEADER] === "1";
    const isUnauthorized = err.response?.status === 401;

    if (isUnauthorized && !skip && !handlingUnauthorized) {
      handlingUnauthorized = true;
      unauthorizedHandler();
      // 并发 401 只处理一次，1 秒后放开
      setTimeout(() => {
        handlingUnauthorized = false;
      }, 1000);
    }

    return Promise.reject(normalizeError(err));
  },
);
