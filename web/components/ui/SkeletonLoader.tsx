"use client";

import { cn } from "@/lib/utils";

interface SkeletonLoaderProps {
  className?: string;
}

export function SkeletonLoader({ className }: SkeletonLoaderProps) {
  return (
    <div className={cn("flex flex-col", className)}>
      {Array.from({ length: 6 }).map((_, i) => (
        <div
          key={i}
          className="flex flex-col gap-2 border-b border-neutral-100 px-3 py-3"
        >
          <div className="flex items-center justify-between">
            <div className="h-4 w-1/3 rounded bg-neutral-100 animate-pulse" />
            <div className="h-4 w-12 rounded bg-neutral-100 animate-pulse" />
          </div>
          <div className="h-3 w-2/3 rounded bg-neutral-100 animate-pulse" />
          <div className="h-3 w-full rounded bg-neutral-100 animate-pulse" />
          <div className="flex items-center gap-2 pt-0.5">
            <div className="h-5 w-16 rounded-full bg-neutral-100 animate-pulse" />
            <div className="h-2 w-2 rounded-full bg-neutral-100 animate-pulse" />
            <div className="h-3 w-8 rounded bg-neutral-100 animate-pulse" />
          </div>
        </div>
      ))}
    </div>
  );
}
