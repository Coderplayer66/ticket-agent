"use client";

import { cn } from "@/lib/utils";
import { EmailRecord } from "@/types";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface EmailItemProps {
  email: EmailRecord;
  selected?: boolean;
  onClick?: () => void;
}

function SentimentDot({ level }: { level: number }) {
  const colors = [
    "bg-neutral-200",
    "bg-success-600",
    "bg-brand-500",
    "bg-warning-200",
    "bg-danger-200",
    "bg-danger-600",
  ];
  return (
    <span
      className={cn(
        "inline-block h-2 w-2 rounded-full",
        colors[Math.min(level, 5)]
      )}
      title={`Sentiment Level ${level}`}
    />
  );
}

export function EmailItem({ email, selected, onClick }: EmailItemProps) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "flex w-full flex-col gap-1.5 border-b border-neutral-100 px-3 py-3 text-left transition-colors",
        selected ? "bg-brand-50" : "hover:bg-neutral-50"
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <span
          className={cn(
            "truncate text-sm",
            email.unread ? "font-semibold text-neutral-900" : "text-neutral-700"
          )}
        >
          {email.sender}
        </span>
        <span className="shrink-0 text-[10px] text-neutral-400">
          {new Date(email.receivedAt).toLocaleDateString("zh-CN", {
            month: "short",
            day: "numeric",
          })}
        </span>
      </div>
      <p
        className={cn(
          "truncate text-xs",
          email.unread
            ? "font-medium text-neutral-900"
            : "text-neutral-600"
        )}
      >
        {email.subject}
      </p>
      <p className="line-clamp-2 text-xs leading-relaxed text-neutral-400">
        {email.preview}
      </p>
      <div className="flex items-center gap-2 pt-0.5">
        <StatusBadge status={email.status} />
        {email.hasReplyDraft && (
          <span className="inline-flex items-center rounded-full border border-brand-100 bg-brand-50 px-2 py-0.5 text-[10px] font-medium text-brand-700">
            Reply draft
          </span>
        )}
        <SentimentDot level={email.sentiment} />
        <span className="text-[10px] text-neutral-400">
          L{email.sentiment}
        </span>
      </div>
    </button>
  );
}
