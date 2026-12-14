"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import { AnalysisDetail, ComplaintAnalysis } from "@/types";
import {
  AlertCircle,
  Bot,
  ChevronDown,
  ChevronUp,
  FileWarning,
  Flame,
  Library,
  RefreshCw,
} from "lucide-react";

interface AIAnalysisPanelProps {
  analysis?: ComplaintAnalysis;
  detail?: AnalysisDetail;
  className?: string;
  runId?: string;
  isRegenerating?: boolean;
  isSavingDraft?: boolean;
  isSendingReply?: boolean;
  onRegenerate?: (prompt: string) => Promise<void> | void;
  onSaveDraft?: (payload: { subject?: string; body: string; prompt?: string }) => Promise<void> | void;
  onSendReply?: (payload: { subject?: string; body: string }) => Promise<void> | void;
  embedded?: boolean;
  showActions?: boolean;
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return (
    <p className="text-[10px] font-semibold uppercase tracking-wider text-neutral-400">
      {children}
    </p>
  );
}

function SentimentDots({ level }: { level: number }) {
  const colors = [
    "",
    "bg-success-600",
    "bg-success-600",
    "bg-warning-200",
    "bg-warning-600",
    "bg-danger-600",
  ];
  const labels: Record<number, string> = {
    1: "Level 1 — calm",
    2: "Level 2 — slightly concerned",
    3: "Level 3 — concerned",
    4: "Level 4 — very frustrated",
    5: "Level 5 — extremely angry",
  };
  return (
    <div className="space-y-1.5">
      <div className="flex gap-[3px]">
        {[1, 2, 3, 4, 5].map((i) => (
          <span
            key={i}
            className={cn(
              "inline-block h-[14px] w-[14px] rounded-full",
              i <= level ? colors[i] : "bg-neutral-200"
            )}
          />
        ))}
      </div>
      <p className="text-[10px] text-neutral-500">{labels[level] ?? `Level ${level}`}</p>
    </div>
  );
}

function CompactSignal({
  icon: Icon,
  label,
  value,
  tone = "neutral",
}: {
  icon: React.ElementType;
  label: string;
  value: string;
  tone?: "neutral" | "brand" | "danger";
}) {
  return (
    <div
      title={`${label}: ${value}`}
      className="flex items-center gap-2 rounded-2xl border border-[#ddd7ca] bg-white px-3 py-2 shadow-sm"
    >
      <div
        className={cn(
          "flex h-8 w-8 items-center justify-center rounded-xl",
          tone === "brand" && "bg-brand-50 text-brand-700",
          tone === "danger" && "bg-danger-50 text-danger-600",
          tone === "neutral" && "bg-neutral-100 text-neutral-600"
        )}
      >
        <Icon className="h-4 w-4" />
      </div>
      <div className="min-w-0">
        <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-neutral-400">
          {label}
        </p>
        <p className="truncate text-xs font-medium text-neutral-700">{value}</p>
      </div>
    </div>
  );
}

function RAGCard({ source }: { source: AnalysisDetail["ragSources"][number] }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div className="mb-2 rounded-md border border-neutral-100 bg-neutral-50 p-2.5">
      <div className="flex items-center justify-between">
        <span className="rounded bg-brand-50 px-1.5 py-0.5 text-[10px] font-medium text-brand-700">
          {source.intent}
        </span>
        <span className="text-[10px] text-neutral-500">
          {Math.round(source.similarity * 100)}% match
        </span>
      </div>
      <p
        className={cn(
          "mt-1.5 text-[11px] leading-relaxed text-neutral-600",
          !expanded && "line-clamp-2"
        )}
      >
        {source.content}
      </p>
      {source.content.length > 80 && (
        <button
          onClick={() => setExpanded((v) => !v)}
          className="mt-1 flex items-center gap-0.5 text-[10px] text-brand-700 hover:underline"
        >
          {expanded ? (
            <>
              <ChevronUp className="h-3 w-3" /> Show less
            </>
          ) : (
            <>
              <ChevronDown className="h-3 w-3" /> Read more
            </>
          )}
        </button>
      )}
    </div>
  );
}

function ActionButton({
  children,
  variant = "neutral",
  disabled,
  title,
  onClick,
}: {
  children: React.ReactNode;
  variant?: "primary" | "neutral" | "danger";
  disabled?: boolean;
  title?: string;
  onClick?: () => void;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      title={title}
      className={cn(
        "flex h-9 w-full items-center justify-center rounded-md px-3 text-xs font-medium transition-colors",
        variant === "primary" &&
          "bg-brand-700 text-white hover:bg-brand-900 disabled:cursor-not-allowed disabled:opacity-50",
        variant === "neutral" &&
          "border border-neutral-200 bg-white text-neutral-700 hover:bg-neutral-50",
        variant === "danger" &&
          "border border-danger-200 bg-white text-danger-600 hover:bg-danger-50"
      )}
    >
      {children}
    </button>
  );
}

export function AIAnalysisPanel({
  analysis,
  detail,
  className,
  runId,
  isRegenerating = false,
  isSavingDraft = false,
  isSendingReply = false,
  onRegenerate,
  onSaveDraft,
  onSendReply,
  embedded = false,
  showActions = true,
}: AIAnalysisPanelProps) {
  const [draftText, setDraftText] = useState(detail?.draft.text ?? "");
  const [prompt, setPrompt] = useState(detail?.draft.prompt ?? "");
  const [showReasoningSummary, setShowReasoningSummary] = useState(false);

  const sentimentLevel = detail?.sentimentLevel ?? analysis?.severity ?? 3;
  const issueType = detail?.issueType ?? analysis?.issueType ?? "—";
  const urgency = detail?.urgency ?? "medium";
  const ragSources = detail?.ragSources ?? [];
  const requiresHuman = detail?.draft.requiresHuman ?? false;
  const hasDraft = detail?.draft.available ?? false;
  const draftMode = detail?.draft.mode ?? "none";
  const reasoningSummary = detail?.draft.reasoningSummary ?? "";
  const [showKnowledgeSources, setShowKnowledgeSources] = useState(false);

  const triggerRegenerate = () => {
    if (!runId || !onRegenerate || isRegenerating) return;
    void onRegenerate(prompt);
  };

  const triggerSaveDraft = () => {
    if (!runId || !onSaveDraft || isSavingDraft) return;
    void onSaveDraft({ body: draftText, prompt });
  };

  const triggerSendReply = () => {
    if (!runId || !onSendReply || isSendingReply) return;
    void onSendReply({ body: draftText });
  };

  return (
    <div
      className={cn(
        embedded
          ? "flex flex-col bg-transparent"
          : "flex w-[380px] shrink-0 flex-col border-l border-[#ddd7ca] bg-[#f7f3eb]",
        className
      )}
    >
      {!embedded && (
        <div className="flex h-[56px] items-center gap-2 border-b border-[#ddd7ca] px-4">
          <Bot className="h-4 w-4 text-brand-500" />
          <span className="text-sm font-semibold text-neutral-900">AI Analysis</span>
        </div>
      )}

      <div className={cn("flex-1 overflow-auto", embedded ? "px-0 py-0" : "px-4 py-4")}>
        {!analysis && !detail ? (
          <div className="flex flex-col items-center justify-center gap-2 py-8 text-neutral-400">
            <AlertCircle className="h-6 w-6" />
            <p className="text-xs">Select an email to see AI analysis</p>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="grid gap-3 md:grid-cols-2">
              <CompactSignal
                icon={FileWarning}
                label="Issue"
                value={issueType}
                tone="brand"
              />
              <div className="rounded-2xl border border-[#ddd7ca] bg-white px-3 py-2 shadow-sm" title={`Sentiment: level ${sentimentLevel}`}>
                <div className="flex items-center gap-2">
                  <div
                    className={cn(
                      "flex h-8 w-8 items-center justify-center rounded-xl",
                      urgency === "critical" ? "bg-danger-50 text-danger-600" : "bg-neutral-100 text-neutral-600"
                    )}
                  >
                    <Flame className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-neutral-400">
                      Sentiment
                    </p>
                    <SentimentDots level={sentimentLevel} />
                  </div>
                </div>
              </div>
            </div>

            <div className="space-y-3 rounded-[24px] border border-[#ddd7ca] bg-white p-4 shadow-sm">
              <div className="flex items-center justify-between">
                <SectionTitle>AI Draft</SectionTitle>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setShowKnowledgeSources((prev) => !prev)}
                    title="Toggle knowledge sources"
                    className={cn(
                      "inline-flex h-8 w-8 items-center justify-center rounded-xl border border-[#ddd7ca] bg-white text-neutral-600 shadow-sm transition hover:bg-neutral-50",
                      ragSources.length === 0 && "opacity-40"
                    )}
                  >
                    <Library className="h-4 w-4" />
                  </button>
                  <button
                    onClick={triggerRegenerate}
                    disabled={!runId || !onRegenerate || isRegenerating}
                    className="flex items-center gap-1 text-[10px] font-medium text-brand-700 hover:underline disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <RefreshCw className={cn("h-3 w-3", isRegenerating && "animate-spin")} />
                    {isRegenerating ? "Regenerating..." : hasDraft ? "Regenerate" : "Generate"}
                  </button>
                </div>
              </div>

              {hasDraft ? (
                <>
                  <div className="flex items-center gap-2">
                    <span className="rounded-full border border-brand-100 bg-brand-50 px-2 py-0.5 text-[10px] font-medium text-brand-700">
                      {draftMode}
                    </span>
                    {requiresHuman && (
                      <span className="rounded-full border border-warning-200 bg-warning-50 px-2 py-0.5 text-[10px] font-medium text-warning-600">
                        human review required
                      </span>
                    )}
                  </div>
                  <textarea
                    key={detail?.draft.text}
                    value={draftText}
                    onChange={(e) => setDraftText(e.target.value)}
                    className="w-full resize-none rounded-md border border-neutral-200 bg-white p-2 text-xs leading-relaxed text-neutral-700 outline-none focus:border-brand-500"
                    style={{ minHeight: "112px" }}
                  />
                  <p className="text-right text-[10px] text-neutral-400">{draftText.length} chars</p>
                  {showKnowledgeSources && ragSources.length > 0 && (
                    <div className="rounded-2xl border border-neutral-200 bg-neutral-50 p-3">
                      <SectionTitle>Knowledge Sources</SectionTitle>
                      <div className="mt-2 space-y-2">
                        {ragSources.map((src, i) => (
                          <RAGCard key={i} source={src} />
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="rounded-[22px] border border-[#ddd7ca] bg-[#f7f4ee] p-3 shadow-inner">
                    <div className="flex items-end gap-3">
                      <textarea
                        value={prompt}
                        onChange={(e) => setPrompt(e.target.value)}
                        placeholder="Ask AI to revise this reply..."
                        className="min-h-[44px] flex-1 resize-none rounded-2xl border border-neutral-200 bg-white px-3 py-2 text-xs leading-5 text-neutral-700 outline-none focus:border-brand-500"
                        style={{ maxHeight: "132px" }}
                      />
                      <button
                        type="button"
                        onClick={triggerRegenerate}
                        disabled={!runId || !onRegenerate || isRegenerating}
                        className="inline-flex h-10 items-center justify-center rounded-2xl bg-slate-900 px-4 text-xs font-medium text-white shadow-sm transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-neutral-300"
                      >
                        {isRegenerating ? "..." : "Send"}
                      </button>
                    </div>
                  </div>
                </>
              ) : (
                <div className="rounded-md border border-neutral-200 bg-white p-3">
                  <p className="text-xs font-medium text-neutral-700">
                    No real draft is available for this case.
                  </p>
                  <p className="mt-1 text-xs leading-5 text-neutral-500">
                    The backend did not generate a customer reply draft yet. You can still provide a regenerate
                    prompt below and let the LLM produce a new version.
                  </p>
                  {showKnowledgeSources && ragSources.length > 0 && (
                    <div className="mt-3 rounded-2xl border border-neutral-200 bg-neutral-50 p-3">
                      <SectionTitle>Knowledge Sources</SectionTitle>
                      <div className="mt-2 space-y-2">
                        {ragSources.map((src, i) => (
                          <RAGCard key={i} source={src} />
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="mt-3 rounded-[22px] border border-[#ddd7ca] bg-[#f7f4ee] p-3 shadow-inner">
                    <div className="flex items-end gap-3">
                      <textarea
                        value={prompt}
                        onChange={(e) => setPrompt(e.target.value)}
                        placeholder="Ask AI to draft a reply..."
                        className="min-h-[44px] flex-1 resize-none rounded-2xl border border-neutral-200 bg-white px-3 py-2 text-xs leading-5 text-neutral-700 outline-none focus:border-brand-500"
                        style={{ maxHeight: "132px" }}
                      />
                      <button
                        type="button"
                        onClick={triggerRegenerate}
                        disabled={!runId || !onRegenerate || isRegenerating}
                        className="inline-flex h-10 items-center justify-center rounded-2xl bg-slate-900 px-4 text-xs font-medium text-white shadow-sm transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-neutral-300"
                      >
                        {isRegenerating ? "..." : "Send"}
                      </button>
                    </div>
                  </div>
                </div>
              )}

              {reasoningSummary && (
                <div className="rounded-2xl border border-neutral-200 bg-neutral-50 p-3">
                  <button
                    type="button"
                    onClick={() => setShowReasoningSummary((prev) => !prev)}
                    className="flex w-full items-center justify-between gap-3 text-left"
                  >
                    <div>
                      <SectionTitle>Reasoning Summary</SectionTitle>
                      {!showReasoningSummary && (
                        <p className="mt-1 line-clamp-1 text-[11px] leading-5 text-neutral-600">
                          {reasoningSummary}
                        </p>
                      )}
                    </div>
                    {showReasoningSummary ? (
                      <ChevronUp className="h-4 w-4 text-neutral-500" />
                    ) : (
                      <ChevronDown className="h-4 w-4 text-neutral-500" />
                    )}
                  </button>
                  {showReasoningSummary && (
                    <p className="mt-3 text-xs leading-5 text-neutral-600">{reasoningSummary}</p>
                  )}
                </div>
              )}
            </div>

            {showActions && (
              <div className="rounded-[24px] border border-[#ddd7ca] bg-white p-4 shadow-sm">
              <div className="flex flex-col gap-2">
                <ActionButton
                  variant="primary"
                  disabled={requiresHuman || !runId || !onSendReply || isSendingReply}
                  title={requiresHuman ? "Requires human review" : undefined}
                  onClick={triggerSendReply}
                >
                  {isSendingReply ? "Sending..." : "Send reply"}
                </ActionButton>
                <ActionButton
                  variant="neutral"
                  disabled={!runId || !onSaveDraft || isSavingDraft}
                  onClick={triggerSaveDraft}
                >
                  {isSavingDraft ? "Saving..." : "Save as draft"}
                </ActionButton>
                <ActionButton variant="neutral">Transfer to agent</ActionButton>
                <ActionButton variant="danger">Archive</ActionButton>
              </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
