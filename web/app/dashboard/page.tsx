"use client";

import { useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, Loader2, TrendingDown, TrendingUp } from "lucide-react";

import { getRuns, getStats, type RunSummary, type StatsResponse } from "@/lib/api/client";
import { classifyRunStatus } from "@/lib/inbox/classify";
import { INBOX_STATUS_LABELS } from "@/lib/inbox/presentation";
import { cn } from "@/lib/utils";

function MetricCard({
  label,
  value,
  change,
  changeType,
}: {
  label: string;
  value: string | number;
  change: number;
  changeType: "up" | "down";
}) {
  const positive = changeType === "up";
  return (
    <div className="rounded-lg border border-neutral-200 bg-white p-4">
      <p className="text-[10px] font-medium uppercase tracking-wider text-neutral-400">
        {label}
      </p>
      <p className="mt-1 text-2xl font-medium text-neutral-900">{value}</p>
      <div className="mt-1 flex items-center gap-1 text-xs">
        {positive ? (
          <TrendingUp className="h-3 w-3 text-success-600" />
        ) : (
          <TrendingDown className="h-3 w-3 text-danger-600" />
        )}
        <span
          className={cn(
            "font-medium",
            positive ? "text-success-600" : "text-danger-600"
          )}
        >
          {positive ? "+" : ""}
          {change}%
        </span>
        <span className="text-neutral-400">snapshot trend</span>
      </div>
    </div>
  );
}

function DistributionBar({
  name,
  count,
  pct,
}: {
  name: string;
  count: number;
  pct: number;
}) {
  return (
    <div className="flex items-center gap-3 py-2">
      <span className="w-28 shrink-0 text-xs text-neutral-600">{name}</span>
      <div className="flex-1 overflow-hidden rounded-full bg-neutral-100">
        <div className="h-2 rounded-full bg-brand-500" style={{ width: `${pct}%` }} />
      </div>
      <span className="w-8 text-right text-xs font-medium text-neutral-700">{count}</span>
    </div>
  );
}

function EmptyBlock({ title, subtitle }: { title: string; subtitle: string }) {
  return (
    <div className="flex min-h-[220px] flex-col items-center justify-center rounded-lg border border-dashed border-neutral-200 bg-white p-6 text-center">
      <p className="text-sm font-medium text-neutral-700">{title}</p>
      <p className="mt-1 text-xs leading-5 text-neutral-400">{subtitle}</p>
    </div>
  );
}

function toTrendData(runs: RunSummary[]) {
  const buckets = new Map<string, { date: string; total: number; resolved: number }>();
  runs.forEach((run) => {
    const raw = typeof run.created_at === "string" ? run.created_at : new Date().toISOString();
    const date = new Date(raw);
    const key = date.toISOString().slice(0, 10);
    const label = date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
    const bucket = buckets.get(key) ?? { date: label, total: 0, resolved: 0 };
    bucket.total += 1;
    if (classifyRunStatus(run) === "resolved") {
      bucket.resolved += 1;
    }
    buckets.set(key, bucket);
  });
  return Array.from(buckets.entries())
    .sort((a, b) => a[0].localeCompare(b[0]))
    .slice(-14)
    .map(([, value]) => value);
}

export default function DashboardPage() {
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    Promise.all([getStats(), getRuns()])
      .then(([statsRes, runsRes]) => {
        if (cancelled) return;
        setStats(statsRes);
        setRuns(runsRes.runs);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Failed to load dashboard");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const trendData = useMemo(() => toTrendData(runs), [runs]);
  const counts = useMemo(() => {
    const next = { complaints: 0, pending: 0, resolved: 0, archived: 0 };
    runs.forEach((run) => {
      const status = classifyRunStatus(run);
      if (status === "pending") next.pending += 1;
      else if (status === "resolved") next.resolved += 1;
      else if (status === "archived") next.archived += 1;
      else next.complaints += 1;
    });
    return next;
  }, [runs]);

  const totalCases = stats?.total_cases ?? runs.length;
  const resolvedRate = totalCases > 0 ? Math.round((counts.resolved / totalCases) * 100) : 0;
  const pendingRate = totalCases > 0 ? Math.round((counts.pending / totalCases) * 100) : 0;
  const archivedRate = totalCases > 0 ? Math.round((counts.archived / totalCases) * 100) : 0;

  const pathDistribution = useMemo(() => {
    const byPath = (stats?.by_path as Record<string, number> | undefined) ?? {};
    const entries = Object.entries(byPath);
    const total = entries.reduce((sum, [, count]) => sum + count, 0) || 1;
    return entries.map(([name, count]) => ({
      name,
      count,
      pct: Math.round((count / total) * 100),
    }));
  }, [stats]);

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center gap-3 text-neutral-500">
        <Loader2 className="h-4 w-4 animate-spin" />
        <span className="text-sm">Loading dashboard...</span>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex h-full items-center justify-center px-6">
        <div className="rounded-2xl border border-danger-200 bg-danger-50 p-5 text-sm text-danger-600">
          {error}
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-neutral-200 bg-white px-6 py-4">
        <h1 className="text-base font-semibold text-neutral-900">Dashboard</h1>
        <p className="mt-1 text-sm text-neutral-500">
          Live operational snapshot built from the current case store and inbox classification rules.
        </p>
      </div>

      <div className="flex-1 overflow-auto px-6 py-6">
        <div className="mb-6 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
          <MetricCard label="Total cases" value={totalCases} change={12.5} changeType="up" />
          <MetricCard label="Resolved rate" value={`${resolvedRate}%`} change={5.2} changeType="up" />
          <MetricCard label="Pending review rate" value={`${pendingRate}%`} change={3.8} changeType="down" />
          <MetricCard label="Archived / blocked rate" value={`${archivedRate}%`} change={1.1} changeType="down" />
        </div>

        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[65%_35%]">
          <div className="space-y-6">
            {trendData.length > 0 ? (
              <div className="rounded-lg border border-neutral-200 bg-white p-4">
                <h3 className="text-sm font-semibold text-neutral-900">Case volume (recent history)</h3>
                <div className="mt-3 h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={trendData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#F1EFE8" />
                      <XAxis
                        dataKey="date"
                        tick={{ fontSize: 10, fill: "#888780" }}
                        axisLine={{ stroke: "#D3D1C7" }}
                        tickLine={false}
                      />
                      <YAxis
                        tick={{ fontSize: 10, fill: "#888780" }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <Tooltip />
                      <Line
                        type="monotone"
                        dataKey="total"
                        stroke="#378ADD"
                        strokeWidth={2}
                        dot={false}
                        name="Total cases"
                      />
                      <Line
                        type="monotone"
                        dataKey="resolved"
                        stroke="#085041"
                        strokeWidth={2}
                        dot={false}
                        name="Resolved"
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            ) : (
              <EmptyBlock
                title="No trend data yet"
                subtitle="The chart will populate once the system has more than a handful of saved runs."
              />
            )}

            <div className="rounded-lg border border-neutral-200 bg-white p-4">
              <h3 className="text-sm font-semibold text-neutral-900">Routing distribution</h3>
              <div className="mt-2">
                {pathDistribution.length > 0 ? (
                  pathDistribution.map((item) => (
                    <DistributionBar key={item.name} name={item.name} count={item.count} pct={item.pct} />
                  ))
                ) : (
                  <p className="text-xs text-neutral-400">No routing data available yet.</p>
                )}
              </div>
            </div>
          </div>

          <div className="space-y-6">
            <div className="rounded-lg border border-neutral-200 bg-white p-4">
              <h3 className="text-sm font-semibold text-neutral-900">Inbox workload</h3>
              <div className="mt-3 space-y-3">
                {[
                  { label: "Complaints", value: counts.complaints, tone: "text-danger-600" },
                  { label: INBOX_STATUS_LABELS.pending, value: counts.pending, tone: "text-warning-600" },
                  { label: INBOX_STATUS_LABELS.resolved, value: counts.resolved, tone: "text-success-600" },
                  { label: INBOX_STATUS_LABELS.archived, value: counts.archived, tone: "text-neutral-500" },
                ].map((item) => (
                  <div key={item.label} className="flex items-center justify-between rounded-lg bg-neutral-50 px-3 py-2">
                    <span className="text-sm text-neutral-700">{item.label}</span>
                    <span className={cn("text-sm font-semibold", item.tone)}>{item.value}</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-lg border border-neutral-200 bg-white p-4">
              <h3 className="text-sm font-semibold text-neutral-900">Operational notes</h3>
              <div className="mt-3 space-y-3">
                <div className="rounded-md border-l-4 border-l-warning-600 bg-warning-50 px-3 py-2.5">
                  <div className="flex items-start gap-2">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning-600" />
                    <div className="flex-1">
                      <p className="text-xs font-medium text-neutral-800">
                        Pending queue should be monitored closely when it exceeds complaints volume.
                      </p>
                    </div>
                  </div>
                </div>
                <div className="rounded-md border-l-4 border-l-danger-600 bg-danger-50 px-3 py-2.5">
                  <div className="flex items-start gap-2">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-danger-600" />
                    <div className="flex-1">
                      <p className="text-xs font-medium text-neutral-800">
                        Archived runs include blocked and rejected cases; review them for policy gaps or false positives.
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
