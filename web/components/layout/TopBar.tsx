"use client";

import { Menu, Search, Bell } from "lucide-react";
import { cn } from "@/lib/utils";
import { useGlobalSearch } from "./SearchContext";
import { useAppShell } from "./AppShell";

interface TopBarProps {
  className?: string;
}

export function TopBar({ className }: TopBarProps) {
  const { query, setQuery } = useGlobalSearch();
  const { sidebarOpen, toggleSidebar } = useAppShell();

  return (
    <header
      className={cn(
        "flex h-[54px] items-center justify-between px-4",
        className
      )}
    >
      <div className="pointer-events-auto flex items-center gap-2">
        <button
          type="button"
          onClick={toggleSidebar}
          className="rounded-xl border border-[#ddd7ca] bg-white p-2 text-neutral-600 shadow-sm transition hover:bg-neutral-50"
          aria-label={sidebarOpen ? "Hide sidebar" : "Show sidebar"}
        >
          <Menu className="h-4 w-4" />
        </button>
      </div>
      <div className="pointer-events-auto flex items-center gap-2">
        <div className="flex items-center rounded-2xl border border-[#ddd7ca] bg-white px-3 py-1.5 shadow-sm">
          <Search className="h-3.5 w-3.5 text-neutral-400" />
          <input
            type="text"
            placeholder="Search sender, subject, content"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="ml-2 w-40 bg-transparent text-sm outline-none placeholder:text-neutral-400 md:w-56"
          />
        </div>
        <button className="relative rounded-2xl border border-[#ddd7ca] bg-white p-2 text-neutral-600 shadow-sm hover:bg-neutral-50">
          <Bell className="h-4 w-4" />
          <span className="absolute right-1 top-1 h-1.5 w-1.5 rounded-full bg-danger-600" />
        </button>
        <div className="flex h-9 w-9 items-center justify-center rounded-full bg-slate-900 text-[11px] font-semibold text-white shadow-sm">
          JD
        </div>
      </div>
    </header>
  );
}
