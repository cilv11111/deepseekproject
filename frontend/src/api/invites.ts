import { api } from "./client";

export interface Invite {
  code: string;
  used_by_display_name: string | null;
  used_at: string | null;
  created_at: string;
}

export async function getInvites(): Promise<Invite[]> {
  const res = await api.get<Invite[]>("/api/invites");
  return res.data;
}

export async function createInvite(): Promise<{ code: string }> {
  const res = await api.post<{ code: string }>("/api/invites");
  return res.data;
}
