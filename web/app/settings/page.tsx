"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  BookOpen,
  Bot,
  CheckCircle2,
  Loader2,
  PanelTopOpen,
  Save,
  Settings,
  Shield,
  Zap,
} from "lucide-react";

import { TopBar } from "@/components/layout/TopBar";
import {
  getSMTPStatus,
  getMailtrapStatus,
  getSystemProfile,
  syncMailtrap,
  testSMTPConnection,
  testMailtrapConnection,
  type MailtrapStatusResponse,
  type SMTPStatusResponse,
  type SystemProfile,
  updateSystemProfile,
  type UpdateSystemProfilePayload,
} from "@/lib/api/client";
import { cn } from "@/lib/utils";

const settingSections = [
  {
    label: "Settings",
    href: "/settings",
    icon: Settings,
    description: "Runtime mode, adapters, and Mailtrap operations.",
  },
  {
    label: "Knowledge base",
    href: "/knowledge",
    icon: BookOpen,
    description: "Review KB documents, chunk coverage, and retrieval quality.",
  },
  {
    label: "Overview",
    href: "/overview",
    icon: PanelTopOpen,
    description: "Open the public-facing product summary and launch narrative.",
  },
];

function ModeCard({
  title,
  body,
  active,
  icon: Icon,
  onClick,
}: {
  title: string;
  body: string;
  active: boolean;
  icon: React.ElementType;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "rounded-2xl border p-4 text-left transition-colors",
        active
          ? "border-brand-500 bg-brand-50"
          : "border-neutral-200 bg-white hover:border-neutral-300"
      )}
    >
      <div className="flex items-start gap-3">
        <div
          className={cn(
            "mt-0.5 rounded-xl p-2",
            active ? "bg-brand-700 text-white" : "bg-neutral-100 text-neutral-600"
          )}
        >
          <Icon className="h-4 w-4" />
        </div>
        <div className="space-y-1">
          <p className="text-sm font-semibold text-neutral-900">{title}</p>
          <p className="text-sm leading-6 text-neutral-600">{body}</p>
        </div>
      </div>
    </button>
  );
}

function InfoRow({
  label,
  value,
}: {
  label: string;
  value: string;
}) {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-neutral-100 py-3 last:border-b-0">
      <span className="text-sm text-neutral-500">{label}</span>
      <span className="text-sm font-medium text-neutral-900">{value}</span>
    </div>
  );
}

function SelectField({
  label,
  value,
  options,
  onChange,
  help,
}: {
  label: string;
  value: string;
  options: Array<{ label: string; value: string }>;
  onChange: (value: string) => void;
  help: string;
}) {
  return (
    <label className="block space-y-2">
      <div>
        <p className="text-sm font-medium text-neutral-900">{label}</p>
        <p className="mt-1 text-xs leading-5 text-neutral-500">{help}</p>
      </div>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-xl border border-neutral-200 bg-white px-3 py-2.5 text-sm text-neutral-900 outline-none transition focus:border-brand-500"
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export default function SettingsPage() {
  const [profile, setProfile] = useState<SystemProfile | null>(null);
  const [draft, setDraft] = useState<UpdateSystemProfilePayload>({
    execution_mode: "assisted",
    notification_adapter: "mock",
    reply_adapter: "reply_mock",
  });
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [mailtrapSyncing, setMailtrapSyncing] = useState(false);
  const [mailtrapTesting, setMailtrapTesting] = useState(false);
  const [mailtrapMessage, setMailtrapMessage] = useState("");
  const [mailtrapStatus, setMailtrapStatus] = useState<MailtrapStatusResponse | null>(null);
  const [smtpStatus, setSMTPStatus] = useState<SMTPStatusResponse | null>(null);
  const [smtpTesting, setSMTPTesting] = useState(false);
  const [smtpMessage, setSMTPMessage] = useState("");

  useEffect(() => {
    let mounted = true;
    getSystemProfile()
      .then((data) => {
        if (!mounted) return;
        setProfile(data);
        setDraft({
          execution_mode: data.execution_mode,
          notification_adapter: data.notification_adapter as UpdateSystemProfilePayload["notification_adapter"],
          reply_adapter: data.reply_adapter as UpdateSystemProfilePayload["reply_adapter"],
        });
      })
      .catch((err) => {
        if (!mounted) return;
        setError(err instanceof Error ? err.message : "Failed to load system profile");
      })
      .finally(() => {
        if (!mounted) return;
        setLoading(false);
      });

    getMailtrapStatus()
      .then((data) => {
        if (!mounted) return;
        setMailtrapStatus(data);
      })
      .catch(() => {
        if (!mounted) return;
        setMailtrapStatus(null);
      });
    getSMTPStatus()
      .then((data) => {
        if (!mounted) return;
        setSMTPStatus(data);
      })
      .catch(() => {
        if (!mounted) return;
        setSMTPStatus(null);
      });
    return () => {
      mounted = false;
    };
  }, []);

  const dirty = useMemo(() => {
    if (!profile || !draft) return false;
    return (
      draft.execution_mode !== profile.execution_mode ||
      draft.notification_adapter !== profile.notification_adapter ||
      draft.reply_adapter !== profile.reply_adapter
    );
  }, [draft, profile]);

  async function handleSave() {
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const next = await updateSystemProfile(draft);
      setProfile(next);
      setDraft({
        execution_mode: next.execution_mode,
        notification_adapter: next.notification_adapter as UpdateSystemProfilePayload["notification_adapter"],
        reply_adapter: next.reply_adapter as UpdateSystemProfilePayload["reply_adapter"],
      });
      const nextSMTPStatus = await getSMTPStatus();
      setSMTPStatus(nextSMTPStatus);
      setSuccess("Settings saved. New runs will use this operating profile.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings");
    } finally {
      setSaving(false);
    }
  }

  async function handleSyncMailtrap() {
    setMailtrapSyncing(true);
    setMailtrapMessage("");
    try {
      const result = await syncMailtrap();
      setMailtrapMessage(
        result.accounts.length > 0
          ? result.accounts
              .map(
                (item) =>
                  `inbox ${item.inbox_id}: fetched ${item.fetched}, complaints ${item.complaints}, enqueued ${item.enqueued}`
              )
              .join(" | ")
          : "Mailtrap inbox is configured but no messages were returned."
      );
      const status = await getMailtrapStatus();
      setMailtrapStatus(status);
    } catch (err) {
      setMailtrapMessage(err instanceof Error ? err.message : "Failed to sync Mailtrap");
    } finally {
      setMailtrapSyncing(false);
    }
  }

  async function handleTestMailtrap() {
    setMailtrapTesting(true);
    setMailtrapMessage("");
    try {
      const result = await testMailtrapConnection();
      setMailtrapMessage(
        result.sample_count > 0
          ? `Mailtrap connected. Sample subject: ${result.sample_subject || "Untitled message"}`
          : "Mailtrap connected, but no sample messages were returned."
      );
    } catch (err) {
      setMailtrapMessage(err instanceof Error ? err.message : "Failed to test Mailtrap connection");
    } finally {
      setMailtrapTesting(false);
    }
  }

  async function handleTestSMTP() {
    setSMTPTesting(true);
    setSMTPMessage("");
    try {
      const result = await testSMTPConnection();
      setSMTPMessage(result.message);
      const status = await getSMTPStatus();
      setSMTPStatus(status);
    } catch (err) {
      setSMTPMessage(err instanceof Error ? err.message : "Failed to test SMTP connection");
    } finally {
      setSMTPTesting(false);
    }
  }

  return (
    <div className="flex h-full flex-col bg-[radial-gradient(circle_at_top_left,_rgba(55,138,221,0.12),_transparent_32%),linear-gradient(180deg,#fffdf7_0%,#f7f7f5_100%)]">
      <TopBar title="Agent Settings" />

      <div className="flex-1 overflow-auto px-6 py-6">
        {loading ? (
          <div className="flex h-full items-center justify-center gap-3 text-neutral-500">
            <Loader2 className="h-4 w-4 animate-spin" />
            <span className="text-sm">Loading the agent operating profile...</span>
          </div>
        ) : draft ? (
          <div className="mx-auto flex w-full max-w-6xl flex-col gap-6">
            <section className="rounded-3xl border border-neutral-200 bg-white/85 p-4 shadow-sm backdrop-blur">
              <div className="grid gap-3 md:grid-cols-3">
                {settingSections.map((item) => {
                  const Icon = item.icon;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      className="rounded-2xl border border-neutral-200 bg-neutral-50/70 p-4 transition hover:border-neutral-300 hover:bg-white"
                    >
                      <div className="flex items-center gap-3">
                        <div className="rounded-xl bg-white p-2 text-neutral-700 shadow-sm">
                          <Icon className="h-4 w-4" />
                        </div>
                        <div>
                          <p className="text-sm font-semibold text-neutral-900">{item.label}</p>
                          <p className="mt-1 text-xs leading-5 text-neutral-500">{item.description}</p>
                        </div>
                      </div>
                    </Link>
                  );
                })}
              </div>
            </section>

            <section className="rounded-3xl border border-neutral-200 bg-white/85 p-6 shadow-sm backdrop-blur">
              <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
                <div className="max-w-2xl space-y-3">
                  <div className="inline-flex items-center gap-2 rounded-full border border-neutral-200 bg-neutral-50 px-3 py-1 text-xs font-semibold uppercase tracking-[0.18em] text-neutral-500">
                    <Bot className="h-3.5 w-3.5" />
                    Live Operating Profile
                  </div>
                  <div>
                    <h2 className="text-2xl font-semibold text-neutral-900">
                      {draft.execution_mode === "autonomous"
                        ? "Autonomous agent"
                        : draft.execution_mode === "assisted"
                          ? "Assisted agent"
                          : "Dry-run agent"}
                    </h2>
                    <p className="mt-2 text-sm leading-6 text-neutral-600">
                      {profile?.summary ?? "Backend profile is unavailable right now. You can still edit local runtime settings and Mailtrap config from this page."}
                    </p>
                  </div>
                </div>

                <div className="flex flex-col items-stretch gap-3 md:min-w-[260px]">
                  <button
                    type="button"
                    onClick={handleSave}
                    disabled={!dirty || saving}
                    className="inline-flex items-center justify-center gap-2 rounded-xl bg-brand-700 px-4 py-3 text-sm font-medium text-white transition hover:bg-brand-900 disabled:cursor-not-allowed disabled:bg-neutral-300"
                  >
                    {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
                    {saving ? "Saving..." : "Save settings"}
                  </button>
                  <div className="rounded-2xl border border-neutral-200 bg-neutral-50 px-4 py-3">
                    <p className="text-xs uppercase tracking-[0.18em] text-neutral-400">
                      Change status
                    </p>
                    <p className="mt-1 text-sm font-medium text-neutral-900">
                      {profile ? (dirty ? "Unsaved changes" : "In sync with runtime") : "Offline draft mode"}
                    </p>
                  </div>
                </div>
              </div>
              {success && (
                <div className="mt-4 rounded-2xl border border-success-600/20 bg-success-50 p-4 text-sm text-success-600">
                  {success}
                </div>
              )}
              {error && (
                <div className="mt-4 rounded-2xl border border-danger-200 bg-danger-50 p-4 text-sm text-danger-600">
                  {error}
                </div>
              )}
            </section>

            <section className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]">
              <div className="rounded-3xl border border-neutral-200 bg-white/90 p-6 shadow-sm">
                <div className="flex items-center gap-2">
                  <Zap className="h-4 w-4 text-brand-700" />
                  <h3 className="text-lg font-semibold text-neutral-900">Mailtrap Intake</h3>
                </div>
                <p className="mt-2 text-sm leading-6 text-neutral-600">
                  Pull sandbox emails from Mailtrap, filter complaints, and enqueue them into the RAG plus AI draft pipeline.
                </p>

                <p className="mt-2 text-xs leading-5 text-neutral-500">
                  Mailtrap credentials are read from environment variables (.env). Update those values and restart the API to change the configuration.
                </p>

                <div className="mt-5 flex flex-wrap gap-3">
                  <button
                    type="button"
                    onClick={handleTestMailtrap}
                    disabled={mailtrapTesting}
                    className="inline-flex items-center justify-center rounded-xl border border-neutral-200 bg-white px-4 py-3 text-sm font-medium text-neutral-800 transition hover:bg-neutral-50 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {mailtrapTesting ? "Testing..." : "Test Mailtrap connection"}
                  </button>
                  <button
                    type="button"
                    onClick={handleSyncMailtrap}
                    disabled={mailtrapSyncing}
                    className="inline-flex items-center justify-center rounded-xl border border-neutral-200 bg-white px-4 py-3 text-sm font-medium text-neutral-800 transition hover:bg-neutral-50 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {mailtrapSyncing ? "Syncing..." : "Sync Mailtrap inbox"}
                  </button>
                </div>

                {mailtrapMessage && (
                  <div className="mt-4 rounded-2xl border border-neutral-200 bg-neutral-50 p-4 text-sm leading-6 text-neutral-700">
                    {mailtrapMessage}
                  </div>
                )}

                {mailtrapStatus && (
                  <div className="mt-4 rounded-2xl border border-neutral-200 bg-neutral-50 p-4">
                    <div className="grid gap-3 md:grid-cols-2">
                      <InfoRow label="Mailtrap configured" value={mailtrapStatus.configured ? "Yes" : "No"} />
                      <InfoRow label="Account ID" value={mailtrapStatus.account_id || "Not set"} />
                      <InfoRow label="Inbox ID" value={mailtrapStatus.inbox_id || "Not set"} />
                      <InfoRow label="Base URL" value={mailtrapStatus.base_url} />
                      <InfoRow
                        label="API token"
                        value={mailtrapStatus.api_token_present ? "Present" : "Missing"}
                      />
                    </div>
                    {mailtrapStatus.last_sync_summary ? (
                      <div className="mt-4 rounded-2xl border border-white/60 bg-white/70 p-3 text-sm leading-6 text-neutral-700">
                        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-neutral-400">
                          Last Sync
                        </p>
                        <p className="mt-2">{mailtrapStatus.last_sync_summary}</p>
                      </div>
                    ) : null}
                  </div>
                )}
              </div>

              <div className="rounded-3xl border border-neutral-200 bg-white/90 p-6 shadow-sm">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-success-600" />
                  <h3 className="text-lg font-semibold text-neutral-900">SMTP Reply Delivery</h3>
                </div>
                <p className="mt-2 text-sm leading-6 text-neutral-600">
                  Outbound customer replies can use Mailtrap SMTP or any SMTP-compatible provider once the sending credentials are configured.
                </p>

                <div className="mt-4 space-y-3">
                  <div className="flex flex-wrap gap-3">
                    <button
                      type="button"
                      onClick={handleTestSMTP}
                      disabled={smtpTesting}
                      className="inline-flex items-center justify-center rounded-xl border border-neutral-200 bg-white px-4 py-3 text-sm font-medium text-neutral-800 transition hover:bg-neutral-50 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {smtpTesting ? "Testing..." : "Test SMTP connection"}
                    </button>
                  </div>

                  {smtpMessage && (
                    <div className="rounded-2xl border border-neutral-200 bg-neutral-50 p-4 text-sm leading-6 text-neutral-700">
                      {smtpMessage}
                    </div>
                  )}

                  {smtpStatus ? (
                    <div className="rounded-2xl border border-neutral-200 bg-neutral-50 p-4">
                      <div className="grid gap-3 md:grid-cols-2">
                        <InfoRow label="SMTP configured" value={smtpStatus.configured ? "Yes" : "No"} />
                        <InfoRow label="Reply adapter selected" value={smtpStatus.reply_adapter_selected ? "Yes" : "No"} />
                        <InfoRow label="Host" value={smtpStatus.host || "Not set"} />
                        <InfoRow label="Port" value={smtpStatus.port || "Not set"} />
                        <InfoRow label="User" value={smtpStatus.user || "Not set"} />
                        <InfoRow label="From email" value={smtpStatus.from_email || "Not set"} />
                        <InfoRow label="Password" value={smtpStatus.password_present ? "Present" : "Missing"} />
                        <InfoRow label="TLS" value={smtpStatus.use_tls ? "Enabled" : "Disabled"} />
                      </div>
                    </div>
                  ) : (
                    <div className="rounded-2xl border border-dashed border-neutral-200 bg-neutral-50 px-4 py-6 text-sm text-neutral-500">
                      SMTP status is unavailable right now.
                    </div>
                  )}

                  <div className="rounded-2xl border border-dashed border-neutral-200 bg-neutral-50 px-4 py-4 text-sm leading-6 text-neutral-600">
                    Set either `SMTP_*` or `MAILTRAP_SMTP_*` in `.env`, then restart the API before enabling `smtp_reply`.
                  </div>
                </div>
              </div>
            </section>

            <section className="grid gap-4 md:grid-cols-3">
              <ModeCard
                title="Dry Run"
                body="Analyze everything, build plans, and never call an external adapter."
                active={draft.execution_mode === "dry_run"}
                icon={Shield}
                onClick={() => setDraft({ ...draft, execution_mode: "dry_run" })}
              />
              <ModeCard
                title="Assisted"
                body="Let the agent prepare execution and reply plans, but require human confirmation."
                active={draft.execution_mode === "assisted"}
                icon={AlertTriangle}
                onClick={() => setDraft({ ...draft, execution_mode: "assisted" })}
              />
              <ModeCard
                title="Autonomous"
                body="Allow low-risk cases to execute and send customer replies automatically when safe."
                active={draft.execution_mode === "autonomous"}
                icon={Zap}
                onClick={() => setDraft({ ...draft, execution_mode: "autonomous" })}
              />
            </section>

            <section className="grid gap-6 md:grid-cols-[1.1fr_0.9fr]">
              <div className="rounded-3xl border border-neutral-200 bg-white p-6 shadow-sm">
                <div className="mb-4 flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-success-600" />
                  <h3 className="text-sm font-semibold text-neutral-900">
                    Editable runtime controls
                  </h3>
                </div>

                <div className="space-y-5">
                  <SelectField
                    label="Notification adapter"
                    value={draft.notification_adapter}
                    options={[
                      { label: "Mock", value: "mock" },
                      { label: "Slack", value: "slack" },
                      { label: "Feishu", value: "feishu" },
                    ]}
                    onChange={(value) =>
                      setDraft({
                        ...draft,
                        notification_adapter: value as UpdateSystemProfilePayload["notification_adapter"],
                      })
                    }
                    help="Controls how internal team notifications are delivered on successful execution."
                  />

                  <SelectField
                    label="Reply adapter"
                    value={draft.reply_adapter}
                    options={[
                      { label: "Reply Mock", value: "reply_mock" },
                      { label: "SMTP Reply", value: "smtp_reply" },
                    ]}
                    onChange={(value) =>
                      setDraft({
                        ...draft,
                        reply_adapter: value as UpdateSystemProfilePayload["reply_adapter"],
                      })
                    }
                    help="Controls which backend is used for customer-facing reply delivery."
                  />
                </div>
              </div>

              <div className="rounded-3xl border border-neutral-200 bg-neutral-900 p-6 text-neutral-50 shadow-sm">
                <p className="text-xs uppercase tracking-[0.18em] text-neutral-400">
                  Live posture
                </p>
                <div className="mt-4">
                  <InfoRow
                    label="Auto execution"
                    value={draft.execution_mode === "autonomous" ? "Enabled" : "Disabled"}
                  />
                  <InfoRow
                    label="High-risk safety rail"
                    value="Human review required"
                  />
                  <InfoRow
                    label="Notification adapter"
                    value={draft.notification_adapter}
                  />
                  <InfoRow
                    label="Reply adapter"
                    value={draft.reply_adapter}
                  />
                  <InfoRow
                    label="LLM status"
                    value={profile.llm_enabled ? "Enabled" : "Disabled"}
                  />
                  <InfoRow label="LLM mode" value={profile.llm_mode} />
                  <InfoRow label="LLM model" value={profile.llm_model} />
                </div>

                <div className="mt-5 rounded-2xl border border-white/10 bg-white/5 p-4 text-sm leading-6 text-neutral-300">
                  Changes here are saved as runtime settings and immediately affect
                  execution planning, worker behavior, and adapter selection for new runs.
                </div>
              </div>
            </section>
          </div>
        ) : null}
      </div>
    </div>
  );
}
