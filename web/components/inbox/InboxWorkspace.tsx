"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { AlertTriangle, Archive, Bot, CheckCircle2, ChevronDown, ChevronUp, Inbox, PauseCircle, RefreshCw, Save, Send } from "lucide-react";

import { AIAnalysisPanel } from "@/components/ai/AIAnalysisPanel";
import { EmailContent } from "@/components/email/EmailContent";
import { EmailListPanel } from "@/components/email/EmailListPanel";
import { useGlobalSearch } from "@/components/layout/SearchContext";
import { EmptyState } from "@/components/ui/EmptyState";
import { SkeletonLoader } from "@/components/ui/SkeletonLoader";
import {
  getRunDetail,
  getRuns,
  regenerateReply,
  saveReplyDraft,
  sendReply,
  type RunDetailResponse,
  RunSummary,
} from "@/lib/api/client";
import { classifyRunStatus } from "@/lib/inbox/classify";
import { INBOX_STATUS_LABELS } from "@/lib/inbox/presentation";
import { AnalysisDetail, ComplaintAnalysis, EmailRecord } from "@/types";

type InboxFilter = "all" | "pending" | "resolved" | "archived" | "complaints";

const FILTER_COPY: Record<
  InboxFilter,
  {
    title: string;
    subtitle: string;
    emptyTitle: string;
    emptySubtitle: string;
    accent: string;
    icon: React.ElementType;
  }
> = {
  all: {
    title: "All cases",
    subtitle: "A blended operational view across every inbox state.",
    emptyTitle: "No cases yet",
    emptySubtitle: "New cases will appear here as soon as the backend starts receiving runs.",
    accent: "text-brand-700 bg-brand-50 border-brand-100",
    icon: Inbox,
  },
  complaints: {
    title: "Complaints inbox",
    subtitle: "Fresh inbound cases that still need active handling, triage, or review.",
    emptyTitle: "No complaints in queue",
    emptySubtitle: "You are caught up on the active complaint stream for now.",
    accent: "text-brand-700 bg-brand-50 border-brand-100",
    icon: AlertTriangle,
  },
  pending: {
    title: INBOX_STATUS_LABELS.pending,
    subtitle: "Cases waiting on approval, missing fields, or a human checkpoint before execution.",
    emptyTitle: "No pending reviews",
    emptySubtitle: "Nothing is currently waiting for manual approval or follow-up.",
    accent: "text-warning-600 bg-warning-50 border-warning-200",
    icon: PauseCircle,
  },
  resolved: {
    title: `${INBOX_STATUS_LABELS.resolved} cases`,
    subtitle: "Finished items that reached a closed operational outcome and can be referenced later.",
    emptyTitle: "No resolved cases",
    emptySubtitle: "Resolved runs will appear here once execution and closure flow are wired through.",
    accent: "text-success-600 bg-success-50 border-success-600/20",
    icon: CheckCircle2,
  },
  archived: {
    title: `${INBOX_STATUS_LABELS.archived} / blocked`,
    subtitle: "Cases that were blocked, rejected, or intentionally removed from the active workflow.",
    emptyTitle: "No archived items",
    emptySubtitle: "Blocked or archived cases will appear here for audit and replay.",
    accent: "text-neutral-700 bg-neutral-100 border-neutral-200",
    icon: Archive,
  },
};

function mapRunToEmail(run: RunSummary): EmailRecord {
  const created = (run.created_at as string) ?? new Date().toISOString();
  const id = (run.run_id as string) ?? "unknown";
  const issue = (run.issue_type as string) ?? "Unknown";
  const sev = (run.severity as string) ?? "medium";
  const path = (run.path as string) ?? "manual";
  const subject = (run.subject as string) ?? `[${issue}] Case ${id.slice(-6)}`;
  const sender = (run.sender as string) ?? "customer@example.com";
  const body =
    (run.email_text as string) ??
    `Case ${id}\nIssue type: ${issue}\nSeverity: ${sev}\nDecision path: ${path}\n\n(Loaded from backend /runs)`;

  const sevMap: Record<string, number> = {
    low: 1,
    medium: 3,
    high: 4,
    critical: 5,
  };

  return {
    id,
    subject,
    sender,
    preview: body.slice(0, 120) || `Severity: ${sev}, Path: ${path}`,
    body,
    status: classifyRunStatus(run),
    sentiment: sevMap[sev] ?? 3,
    receivedAt: created,
    unread: path === "block" || path === "approval",
    hasReplyDraft: Boolean(run.has_reply_draft),
  };
}

function buildAnalysis(email: EmailRecord, runDetail?: RunDetailResponse | null): ComplaintAnalysis {
  return {
    id: `analysis-${email.id}`,
    emailId: email.id,
    issueType:
      runDetail?.extracted_fields?.issue_type ??
      email.subject.replace(/\[|\].*/g, ""),
    severity: email.sentiment,
    productArea: runDetail?.extracted_fields?.product_area ?? "General",
    customerName: runDetail?.extracted_fields?.customer_name ?? "Customer",
    decision: email.status === "ai_draft" ? INBOX_STATUS_LABELS.ai_draft : INBOX_STATUS_LABELS.manual,
    reason: runDetail?.decision?.reason ?? "Mapped from backend run data.",
    confidence: runDetail?.reply_draft?.confidence ?? 0.85,
  };
}

function buildDetail(email: EmailRecord, runDetail?: RunDetailResponse | null): AnalysisDetail {
  const replyEnabled = Boolean(runDetail?.reply_draft?.enabled);
  const replySources = runDetail?.reply_draft?.sources ?? [];
  return {
    issueType:
      runDetail?.extracted_fields?.issue_type ??
      email.subject.replace(/\[|\].*/g, ""),
    confidence: runDetail?.reply_draft?.confidence ?? 0.85,
    sentimentLevel: email.sentiment,
    urgency: email.sentiment >= 4 ? "critical" : email.sentiment >= 3 ? "high" : "medium",
    ragSources: replySources.map((source) => ({
      intent: "reply_source",
      similarity: runDetail?.reply_draft?.confidence ?? 0.88,
      content: source,
    })),
    draft: {
      text: replyEnabled
        ? (runDetail?.reply_draft?.body ?? "")
        : "No real customer reply draft was generated for this case.",
      requiresHuman: runDetail?.reply_draft?.requires_human_review ?? true,
      available: replyEnabled,
      mode: runDetail?.reply_draft?.mode ?? "none",
      prompt: runDetail?.reply_draft?.regeneration_prompt ?? "",
      reasoningSummary: runDetail?.reply_draft?.reasoning_summary ?? "",
      thinkingTrace: runDetail?.reply_draft?.thinking_trace ?? [],
    },
  };
}

function filterEmails(emails: EmailRecord[], filter: InboxFilter): EmailRecord[] {
  if (filter === "all" || filter === "complaints") return emails;
  return emails.filter((email) => email.status === filter);
}

export function InboxWorkspace({ filter }: { filter: InboxFilter }) {
  const { query } = useGlobalSearch();
  const [listWidth, setListWidth] = useState(360);
  const [caseExpanded, setCaseExpanded] = useState(true);
  const [analysisExpanded, setAnalysisExpanded] = useState(true);
  const [emails, setEmails] = useState<EmailRecord[]>([]);
  const [runDetail, setRunDetail] = useState<RunDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [regenerating, setRegenerating] = useState(false);
  const [savingDraft, setSavingDraft] = useState(false);
  const [sendingReply, setSendingReply] = useState(false);
  const [selectedId, setSelectedId] = useState<string | undefined>();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getRuns()
      .then((res) => {
        if (cancelled) return;
        const mapped = filterEmails(res.runs.map(mapRunToEmail), filter);
        setEmails(mapped);
        setSelectedId(mapped[0]?.id);
        setError(null);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Failed to load cases");
        toast.error("Failed to load cases from API");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [filter]);

  const normalizedQuery = query.trim().toLowerCase();
  const visibleEmails = normalizedQuery
    ? emails.filter((email) =>
        [email.subject, email.sender, email.preview, email.body]
          .join(" ")
          .toLowerCase()
          .includes(normalizedQuery)
      )
    : emails;
  const selectedEmail = visibleEmails.find((e) => e.id === selectedId) ?? visibleEmails[0];

  useEffect(() => {
    if (!selectedEmail?.id) return;
    let cancelled = false;
    getRunDetail(selectedEmail.id)
      .then((detail) => {
        if (!cancelled) setRunDetail(detail);
      })
      .catch(() => {
        if (!cancelled) setRunDetail(null);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedEmail?.id]);

  const activeRunDetail = runDetail?.run_id === selectedEmail?.id ? runDetail : null;
  const analysis = selectedEmail ? buildAnalysis(selectedEmail, activeRunDetail) : undefined;
  const detail = selectedEmail ? buildDetail(selectedEmail, activeRunDetail) : undefined;
  const copy = FILTER_COPY[filter];

  const startResize = (event: React.MouseEvent<HTMLDivElement>) => {
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = listWidth;

    const onMove = (moveEvent: MouseEvent) => {
      const next = Math.min(520, Math.max(280, startWidth + moveEvent.clientX - startX));
      setListWidth(next);
    };

    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };

    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  const handleRegenerate = async (prompt: string) => {
    if (!selectedEmail?.id) return;
    setRegenerating(true);
    try {
      const next = await regenerateReply(selectedEmail.id, prompt);
      setRunDetail(next);
      toast.success("Reply draft regenerated with the current LLM backend");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to regenerate reply draft");
    } finally {
      setRegenerating(false);
    }
  };

  const handleSaveDraft = async (payload: { subject?: string; body: string; prompt?: string }) => {
    if (!selectedEmail?.id) return;
    setSavingDraft(true);
    try {
      const next = await saveReplyDraft(selectedEmail.id, payload);
      setRunDetail(next);
      toast.success("Reply draft saved to the case");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to save reply draft");
    } finally {
      setSavingDraft(false);
    }
  };

  const handleSendReply = async (payload: { subject?: string; body: string }) => {
    if (!selectedEmail?.id) return;
    setSendingReply(true);
    try {
      const next = await sendReply(selectedEmail.id, payload);
      setRunDetail(next);
      toast.success("Customer reply sent through the configured adapter");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to send reply");
    } finally {
      setSendingReply(false);
    }
  };

  if (loading) {
    return (
      <>
        <div className="flex w-[280px] shrink-0 flex-col border-r border-neutral-200 bg-white">
          <div className="flex h-[44px] items-center border-b border-neutral-200 px-3">
            <span className="text-xs text-neutral-400">Loading...</span>
          </div>
          <SkeletonLoader />
        </div>
        <div className="flex flex-1 items-center justify-center border-r border-neutral-200 bg-white">
          <EmptyState title="Loading" subtitle="Fetching cases from API..." />
        </div>
        <div className="w-[260px] shrink-0 bg-neutral-50" />
      </>
    );
  }

  if (error) {
    return (
      <>
        <EmailListPanel emails={[]} />
        <div className="flex flex-1 items-center justify-center border-r border-neutral-200 bg-white">
          <EmptyState title="API Error" subtitle={error} className="text-danger-600" />
        </div>
        <div className="w-[260px] shrink-0 bg-neutral-50" />
      </>
    );
  }

  if (emails.length === 0) {
    return (
      <>
        <EmailListPanel emails={[]} />
        <div className="flex flex-1 items-center justify-center border-r border-neutral-200 bg-white">
          <EmptyState
            title={copy.emptyTitle}
            subtitle={copy.emptySubtitle}
          />
        </div>
        <div className="w-[260px] shrink-0 bg-neutral-50" />
      </>
    );
  }

  if (visibleEmails.length === 0) {
    return (
      <>
        <EmailListPanel emails={visibleEmails} />
        <div className="flex flex-1 items-center justify-center border-r border-neutral-200 bg-white">
          <EmptyState
            title="No matching results"
            subtitle={`Nothing in this inbox matches “${query}”. Try a different keyword.`}
          />
        </div>
        <div className="w-[260px] shrink-0 bg-neutral-50" />
      </>
    );
  }

  return (
    <>
      <div
        className="flex shrink-0"
        style={{ width: `${listWidth}px`, minWidth: 280, maxWidth: 520 }}
      >
        <EmailListPanel
          emails={visibleEmails}
          selectedId={selectedEmail?.id}
          onSelect={setSelectedId}
          className="w-full min-w-0"
        />
      </div>
      <div
        onMouseDown={startResize}
        className="hidden w-1.5 shrink-0 cursor-col-resize bg-[#e3dccd] transition hover:bg-[#cbbd9b] lg:block"
      />
      <div className="flex min-w-0 flex-1 flex-col bg-[#f8f5ef]">
        <div className="min-h-0 flex-1 overflow-auto px-6 py-6">
          <div className="mx-auto max-w-[1280px] space-y-6">
            <section className="rounded-[28px] border border-[#ddd7ca] bg-[#fdfbf7] p-6 shadow-sm">
              <div className="mb-3 flex items-center justify-between gap-3">
                <button
                  type="button"
                  onClick={() => setCaseExpanded((prev) => !prev)}
                  className="flex min-w-0 flex-1 items-center justify-between text-left"
                >
                  <div className="flex items-center gap-2">
                    <Bot className="h-4 w-4 text-brand-500" />
                    <h3 className="text-xs font-semibold uppercase tracking-[0.16em] text-neutral-500">
                      Case workspace
                    </h3>
                  </div>
                  {caseExpanded ? (
                    <ChevronUp className="h-4 w-4 text-neutral-500" />
                  ) : (
                    <ChevronDown className="h-4 w-4 text-neutral-500" />
                  )}
                </button>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleRegenerate(detail?.draft.prompt ?? "")}
                    disabled={!selectedEmail?.id || regenerating}
                    title="Regenerate"
                    className="inline-flex h-8 w-8 items-center justify-center rounded-xl border border-[#ddd7ca] bg-white text-neutral-700 shadow-sm transition hover:bg-neutral-50 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <RefreshCw className={`h-4 w-4 ${regenerating ? "animate-spin" : ""}`} />
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      detail && void handleSaveDraft({ body: detail.draft.text, prompt: detail.draft.prompt })
                    }
                    disabled={!selectedEmail?.id || savingDraft}
                    title="Save"
                    className="inline-flex h-8 w-8 items-center justify-center rounded-xl border border-[#ddd7ca] bg-white text-neutral-700 shadow-sm transition hover:bg-neutral-50 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <Save className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => detail && void handleSendReply({ body: detail.draft.text })}
                    disabled={!selectedEmail?.id || sendingReply || Boolean(detail?.draft.requiresHuman)}
                    title="Send"
                    className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-slate-900 text-white shadow-sm transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-neutral-300"
                  >
                    <Send className="h-4 w-4" />
                  </button>
                </div>
              </div>
              {caseExpanded && (
                <EmailContent
                  embedded
                  email={selectedEmail}
                  similarComplaints={selectedEmail && selectedEmail.sentiment >= 4 ? 6 : 0}
                  thread={
                    selectedEmail
                      ? [
                          {
                            id: `${selectedEmail.id}-t1`,
                            subject: "Re: " + selectedEmail.subject,
                            sender: selectedEmail.sender,
                            senderName: selectedEmail.senderName,
                            body: "Previous message in this thread for reference.",
                            receivedAt: new Date(new Date(selectedEmail.receivedAt).getTime() - 3600000).toISOString(),
                          },
                        ]
                      : undefined
                  }
                />
              )}
            </section>

            <section className="rounded-[28px] border border-[#ddd7ca] bg-[#fdfbf7] p-6 shadow-sm">
              <button
                type="button"
                onClick={() => setAnalysisExpanded((prev) => !prev)}
                className="mb-3 flex w-full items-center justify-between text-left"
              >
                <div className="flex items-center gap-2">
                  <Bot className="h-4 w-4 text-brand-500" />
                  <h3 className="text-xs font-semibold uppercase tracking-[0.16em] text-neutral-500">
                    AI analysis
                  </h3>
                </div>
                {analysisExpanded ? (
                  <ChevronUp className="h-4 w-4 text-neutral-500" />
                ) : (
                  <ChevronDown className="h-4 w-4 text-neutral-500" />
                )}
              </button>
              {analysisExpanded && (
                <AIAnalysisPanel
                  embedded
                  showActions={false}
                  key={[
                    selectedEmail?.id ?? "none",
                    activeRunDetail?.reply_draft?.body ?? "",
                    activeRunDetail?.reply_draft?.regeneration_prompt ?? "",
                    activeRunDetail?.reply_draft?.reasoning_summary ?? "",
                    (activeRunDetail?.reply_draft?.thinking_trace ?? []).join("|"),
                    String(activeRunDetail?.reply_draft?.confidence ?? ""),
                  ].join("::")}
                  analysis={analysis}
                  detail={detail}
                  runId={selectedEmail?.id}
                  isRegenerating={regenerating}
                  onRegenerate={handleRegenerate}
                  isSavingDraft={savingDraft}
                  isSendingReply={sendingReply}
                  onSaveDraft={handleSaveDraft}
                  onSendReply={handleSendReply}
                />
              )}
            </section>
          </div>
        </div>
      </div>
    </>
  );
}
