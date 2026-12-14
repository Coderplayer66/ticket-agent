"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { getRuns, type RunSummary } from "@/lib/api/client";
import { classifyRunStatus } from "@/lib/inbox/classify";
import { INBOX_STATUS_LABELS } from "@/lib/inbox/presentation";
import { useAppShell } from "@/components/layout/AppShell";
import {
  Inbox,
  Clock,
  CheckCircle2,
  Archive,
  Settings,
  AlertTriangle,
  ChevronLeft,
} from "lucide-react";

type BadgeVariant = "red" | "blue" | "gray";

type NavItemConfig = {
  label: string;
  href: string;
  icon: React.ElementType;
  badgeVariant?: BadgeVariant;
};

const inboxItemsBase: NavItemConfig[] = [
  {
    label: "Complaints",
    href: "/inbox/complaints",
    icon: AlertTriangle,
    badgeVariant: "red",
  },
  {
    label: INBOX_STATUS_LABELS.pending,
    href: "/inbox/pending",
    icon: Clock,
    badgeVariant: "blue",
  },
  {
    label: INBOX_STATUS_LABELS.resolved,
    href: "/inbox/resolved",
    icon: CheckCircle2,
    badgeVariant: "gray",
  },
  {
    label: INBOX_STATUS_LABELS.archived,
    href: "/inbox/archived",
    icon: Archive,
  },
];

function NavLink({
  item,
}: {
  item: {
    label: string;
    href: string;
    icon: React.ElementType;
    badge?: number;
    badgeVariant?: "red" | "blue" | "gray";
  };
}) {
  const pathname = usePathname();
  const active = pathname === item.href;
  const Icon = item.icon;

  return (
    <Link
      href={item.href}
      className={cn(
        "flex items-center gap-2 rounded-md px-2 py-1.5 text-sm transition-colors",
        active
          ? "bg-neutral-100 text-neutral-900 font-medium"
          : "text-neutral-600 hover:bg-neutral-50 hover:text-neutral-900"
      )}
    >
      <Icon className="h-4 w-4 shrink-0" />
      <span className="flex-1 truncate">{item.label}</span>
      {item.badge !== undefined && (
        <span
          className={cn(
            "ml-auto inline-flex h-5 min-w-[18px] items-center justify-center rounded-full px-1.5 text-[10px] font-semibold",
            item.badgeVariant === "red" && "bg-danger-600 text-white",
            item.badgeVariant === "blue" && "bg-brand-500 text-white",
            item.badgeVariant === "gray" && "bg-neutral-200 text-neutral-600"
          )}
        >
          {item.badge}
        </span>
      )}
    </Link>
  );
}

export function Sidebar() {
  const { sidebarOpen, toggleSidebar } = useAppShell();
  const pathname = usePathname();
  const [counts, setCounts] = useState({
    complaints: 0,
    pending: 0,
    resolved: 0,
    archived: 0,
  });

  useEffect(() => {
    let cancelled = false;
    getRuns()
      .then((res) => {
        if (cancelled) return;
        const next = { complaints: 0, pending: 0, resolved: 0, archived: 0 };
        res.runs.forEach((run: RunSummary) => {
          const status = classifyRunStatus(run);
          if (status === "pending") next.pending += 1;
          else if (status === "resolved") next.resolved += 1;
          else if (status === "archived") next.archived += 1;
          else next.complaints += 1;
        });
        setCounts(next);
      })
      .catch(() => {
        if (!cancelled) {
          setCounts({ complaints: 0, pending: 0, resolved: 0, archived: 0 });
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const inboxItems = inboxItemsBase.map((item) => {
    if (item.href === "/inbox/complaints") return { ...item, badge: counts.complaints };
    if (item.href === "/inbox/pending") return { ...item, badge: counts.pending };
    if (item.href === "/inbox/resolved") return { ...item, badge: counts.resolved };
    if (item.href === "/inbox/archived") return { ...item, badge: counts.archived };
    return item;
  });

  return (
    <aside
      className={cn(
        "flex shrink-0 flex-col border-r border-[#ddd7ca] bg-[#f7f4ee] transition-all duration-300",
        sidebarOpen ? "w-[236px] opacity-100" : "w-0 overflow-hidden border-r-0 opacity-0"
      )}
    >
      <div className="border-b border-[#ddd7ca] px-4 py-4">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="rounded-2xl bg-slate-900 p-2 text-white shadow-sm">
              <Inbox className="h-4 w-4" />
            </div>
            <div>
              <p className="text-sm font-semibold text-neutral-900">TicketAgent</p>
              <p className="text-xs text-neutral-500">After-sales workspace</p>
            </div>
          </div>
          <button
            type="button"
            onClick={toggleSidebar}
            className="rounded-xl border border-[#ddd7ca] bg-white p-2 text-neutral-500 shadow-sm transition hover:bg-neutral-50"
            aria-label="Hide sidebar"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
        </div>
      </div>

      <nav className="flex-1 overflow-auto px-3 py-4 space-y-5">
        <div>
          <p className="px-2 text-[10px] font-semibold uppercase tracking-[0.18em] text-neutral-400 mb-2">
            Queue
          </p>
          <div className="space-y-0.5">
            {inboxItems.map((item) => (
              <NavLink key={item.href} item={item} />
            ))}
          </div>
        </div>
      </nav>

      <div className="border-t border-[#ddd7ca] px-4 py-4">
        <Link
          href="/settings"
          title="Settings"
          className={cn(
            "flex h-11 w-11 items-center justify-center rounded-2xl border bg-white shadow-sm transition",
            pathname === "/settings" || pathname === "/knowledge" || pathname === "/overview"
              ? "border-slate-900 text-slate-900"
              : "border-[#ddd7ca] text-neutral-500 hover:bg-neutral-50"
          )}
        >
          <Settings className="h-4 w-4" />
        </Link>
      </div>
    </aside>
  );
}
