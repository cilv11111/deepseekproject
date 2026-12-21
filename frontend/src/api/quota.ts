import { api } from "./client";

export interface Book {
  limit: number;
  used: number;
  remaining: number;
}

export interface QuotaResponse {
  flash: Book;
  pro: Book;
  search: Book;
}

export async function getQuota(): Promise<QuotaResponse> {
  const res = await api.get<QuotaResponse>("/api/quota");
  return res.data;
}
