import type { ReactNode } from "react";

import Sidebar from "./Sidebar";
import type { ConversationSummary } from "../api/conversations";
import type { QuotaResponse } from "../api/quota";

interface Props {
  items: ConversationSummary[];
  currentId: number | null;
  quota: QuotaResponse | null;
  onSelect: (id: number) => void;
  onCreate: () => void;
  onDelete: (id: number) => void;
  onRefreshQuota: () => void;
  children: ReactNode;
}

export default function ChatLayout({
  items,
  currentId,
  quota,
  onSelect,
  onCreate,
  onDelete,
  onRefreshQuota,
  children,
}: Props) {
  return (
    <div className="flex h-screen overflow-hidden bg-white">
      <Sidebar
        items={items}
        currentId={currentId}
        quota={quota}
        onSelect={onSelect}
        onCreate={onCreate}
        onDelete={onDelete}
        onRefreshQuota={onRefreshQuota}
      />
      <main className="flex min-w-0 flex-1 flex-col">{children}</main>
    </div>
  );
}
