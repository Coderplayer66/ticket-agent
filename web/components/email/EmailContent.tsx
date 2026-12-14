"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import { EmailRecord, ThreadEmail } from "@/types";
import { AlertTriangle, ChevronDown, ChevronUp } from "lucide-react";

interface EmailContentProps {
  email?: EmailRecord;
  thread?: ThreadEmail[];
  similarComplaints?: number;
  onViewPattern?: () => void;
  className?: string;
  embedded?: boolean;
}

function formatDate(iso: string) {
  return new Date(iso).toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function ThreadCollapse({ thread }: { thread?: ThreadEmail[] }) {
  const [expanded, setExpanded] = useState(false);
  if (!thread || thread.length === 0) return null;

  return (
    <div className="mt-4">
      {!expanded ? (
        <button
          onClick={() => setExpanded(true)}
          className="flex items-center gap-1 text-xs text-brand-700 hover:underline"
        >
          <ChevronDown className="h-3.5 w-3.5" />
          {thread.length} earlier messages
        </button>
      ) : (
        <div className="space-y-3">
          <button
            onClick={() => setExpanded(false)}
            className="flex items-center gap-1 text-xs text-brand-700 hover:underline"
          >
            <ChevronUp className="h-3.5 w-3.5" />
            Collapse
          </button>
          {thread.map((t, i) => (
            <div key={t.id}>
              {i > 0 && <div className="my-3 border-t border-neutral-200" />}
              <div className="flex items-center gap-2 text-xs text-neutral-500">
                <div className="h-5 w-5 rounded-full bg-neutral-200 flex items-center justify-center text-[10px] font-medium text-neutral-600">
                  {(t.senderName ?? t.sender)[0]?.toUpperCase()}
                </div>
                <span className="font-medium text-neutral-700">
                  {t.senderName ?? t.sender}
                </span>
                <span className="text-neutral-400">{t.sender}</span>
                <span className="text-neutral-300">·</span>
                <span>{formatDate(t.receivedAt)}</span>
              </div>
              <p className="mt-2 text-sm leading-relaxed text-neutral-600">
                {t.body}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function EmailContent({
  email,
  thread,
  similarComplaints = 0,
  onViewPattern,
  className,
  embedded = false,
}: EmailContentProps) {
  if (!email) {
    return (
      <div
        className={cn(
          "flex flex-1 items-center justify-center bg-white",
          className
        )}
      >
        <p className="text-sm text-neutral-400">Select an email to view</p>
      </div>
    );
  }

  const initials = (email.senderName ?? email.sender)[0]?.toUpperCase() ?? "?";

  return (
    <div
      className={cn(
        "flex flex-1 flex-col overflow-hidden",
        embedded ? "bg-transparent" : "bg-[#f8f5ef]",
        className
      )}
    >
      {/* Warning banner */}
      {similarComplaints >= 5 && (
        <div className={cn("flex items-center gap-2 rounded-2xl border border-warning-200 bg-warning-50 px-4 py-3 shadow-sm", embedded ? "mx-0 mt-0 mb-4" : "mx-6 mt-4")}>
          <AlertTriangle className="h-4 w-4 shrink-0 text-warning-600" />
          <span className="flex-1 text-xs text-warning-600">
            {similarComplaints} similar complaints in the last hour — possible
            systematic issue
          </span>
          <button
            onClick={onViewPattern}
            className="text-xs font-medium text-brand-700 hover:underline"
          >
            View pattern
          </button>
        </div>
      )}

      {/* Header */}
      <div className={cn(embedded ? "px-0 py-0 pb-4" : "px-6 py-6")}>
        <h2 className="text-lg font-semibold leading-snug text-neutral-900">
          {email.subject}
        </h2>
        <div className="mt-3 flex flex-wrap items-center gap-2 text-sm text-neutral-500">
          <div className="flex items-center gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-full bg-neutral-100 text-xs font-semibold text-neutral-600">
              {initials}
            </div>
            <span className="font-medium text-neutral-700">
              {email.senderName ?? email.sender}
            </span>
          </div>
          <span className="text-neutral-400">{email.sender}</span>
          <span className="text-neutral-300">·</span>
          <span>{formatDate(email.receivedAt)}</span>
        </div>
      </div>

      <div className={cn("flex-1 overflow-auto", embedded ? "px-0 pb-0" : "px-6 pb-6")}>
        {/* Body */}
        <div className="rounded-[28px] border border-[#ddd7ca] bg-white p-6 shadow-sm">
          <p className="whitespace-pre-wrap text-xs leading-6 text-neutral-700">
            {email.body}
          </p>
        </div>

        {/* Thread */}
        <ThreadCollapse thread={thread} />
      </div>
    </div>
  );
}
