"use client";

import { cn } from "@/lib/utils";
import { EmailStatus } from "@/types";
import { INBOX_STATUS_LABELS } from "@/lib/inbox/presentation";

const STATUS_CONFIG: Record<
  EmailStatus,
  { label: string; bg: string; text: string; border: string }
> = {
  critical: {
    label: INBOX_STATUS_LABELS.critical,
    bg: "bg-danger-50",
    text: "text-danger-600",
    border: "border-danger-200",
  },
  pending: {
    label: INBOX_STATUS_LABELS.pending,
    bg: "bg-warning-50",
    text: "text-warning-600",
    border: "border-warning-200",
  },
  resolved: {
    label: INBOX_STATUS_LABELS.resolved,
    bg: "bg-success-50",
    text: "text-success-600",
    border: "border-success-50",
  },
  ai_draft: {
    label: INBOX_STATUS_LABELS.ai_draft,
    bg: "bg-brand-50",
    text: "text-brand-700",
    border: "border-brand-100",
  },
  manual: {
    label: INBOX_STATUS_LABELS.manual,
    bg: "bg-neutral-100",
    text: "text-neutral-600",
    border: "border-neutral-200",
  },
  archived: {
    label: INBOX_STATUS_LABELS.archived,
    bg: "bg-neutral-50",
    text: "text-neutral-400",
    border: "border-neutral-100",
  },
};

interface StatusBadgeProps {
  status: EmailStatus;
  className?: string;
}

export function StatusBadge({ status, className }: StatusBadgeProps) {
  const config = STATUS_CONFIG[status];
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium",
        config.bg,
        config.text,
        config.border,
        className
      )}
    >
      {config.label}
    </span>
  );
}
