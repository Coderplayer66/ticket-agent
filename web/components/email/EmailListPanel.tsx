"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import { EmailRecord } from "@/types";
import { EmailItem } from "./EmailItem";
import { EmptyState } from "@/components/ui/EmptyState";
import { Filter } from "lucide-react";
import { INBOX_STATUS_LABELS } from "@/lib/inbox/presentation";

interface EmailListPanelProps {
  emails: EmailRecord[];
  selectedId?: string;
  onSelect?: (id: string) => void;
  className?: string;
}

export function EmailListPanel({
  emails,
  selectedId,
  onSelect,
  className,
}: EmailListPanelProps) {
  const [filter, setFilter] = useState("all");

  const filtered =
    filter === "all"
      ? emails
      : emails.filter((e) => e.status === filter);

  return (
    <div className={cn("flex w-[340px] shrink-0 flex-col border-r border-[#ddd7ca] bg-[#fbfaf7]", className)}>
      <div className="flex h-[56px] items-center gap-2 border-b border-[#ddd7ca] px-4">
        <Filter className="h-3.5 w-3.5 text-neutral-400" />
        <select
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          className="rounded-xl bg-transparent text-sm outline-none text-neutral-700"
        >
          <option value="all">All</option>
          <option value="critical">Urgent</option>
          <option value="ai_draft">{INBOX_STATUS_LABELS.ai_draft}</option>
          <option value="manual">{INBOX_STATUS_LABELS.manual}</option>
          <option value="pending">{INBOX_STATUS_LABELS.pending}</option>
          <option value="resolved">{INBOX_STATUS_LABELS.resolved}</option>
          <option value="archived">{INBOX_STATUS_LABELS.archived}</option>
        </select>
        <span className="ml-auto rounded-full border border-[#ddd7ca] bg-white px-2.5 py-1 text-[11px] text-neutral-500">
          {filtered.length}
        </span>
      </div>

      <div className="flex-1 overflow-auto px-2 py-2">
        {filtered.length === 0 ? (
          <EmptyState />
        ) : (
          filtered.map((email) => (
            <EmailItem
              key={email.id}
              email={email}
              selected={selectedId === email.id}
              onClick={() => onSelect?.(email.id)}
            />
          ))
        )}
      </div>
    </div>
  );
}
