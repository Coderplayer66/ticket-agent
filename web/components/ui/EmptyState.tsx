"use client";

import { Inbox } from "lucide-react";
import { cn } from "@/lib/utils";

interface EmptyStateProps {
  title?: string;
  subtitle?: string;
  className?: string;
}

export function EmptyState({
  title = "No emails",
  subtitle = "There are no emails to display.",
  className,
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-2 p-8 text-neutral-400",
        className
      )}
    >
      <Inbox className="h-8 w-8 text-neutral-300" />
      <p className="text-sm font-medium">{title}</p>
      <p className="text-xs">{subtitle}</p>
    </div>
  );
}
