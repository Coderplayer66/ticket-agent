/* ───────────────────────────────────────────────
   PART 1 — Shared Core Types
   ─────────────────────────────────────────────── */

export type EmailStatus =
  | "critical"
  | "pending"
  | "resolved"
  | "ai_draft"
  | "manual"
  | "archived";

export interface EmailRecord {
  id: string;
  subject: string;
  sender: string;
  senderName?: string;
  preview: string;
  body: string;
  status: EmailStatus;
  sentiment: number; // 1-5
  receivedAt: string; // ISO date
  unread?: boolean;
  hasReplyDraft?: boolean;
}

export interface ThreadEmail {
  id: string;
  subject: string;
  sender: string;
  senderName?: string;
  body: string;
  receivedAt: string;
}

export interface ComplaintAnalysis {
  id: string;
  emailId: string;
  issueType: string;
  severity: number;
  productArea: string;
  accountId?: string;
  customerName?: string;
  decision: string;
  reason: string;
  confidence: number;
}

/* ───────────────────────────────────────────────
   PART 2 — AI Analysis Panel Types
   ─────────────────────────────────────────────── */

export interface RagSource {
  intent: string;
  similarity: number; // 0-1
  content: string;
}

export interface AiDraft {
  text: string;
  requiresHuman: boolean;
  available?: boolean;
  mode?: string;
  prompt?: string;
  reasoningSummary?: string;
  thinkingTrace?: string[];
}

export interface AnalysisDetail {
  issueType: string;
  confidence: number;
  sentimentLevel: number; // 1-5
  urgency: "low" | "medium" | "high" | "critical";
  ragSources: RagSource[];
  draft: AiDraft;
}

/* ───────────────────────────────────────────────
   PART 3 — Navigation Types
   ─────────────────────────────────────────────── */

export interface NavItem {
  label: string;
  href: string;
  icon?: string;
  badge?: number | string;
  badgeVariant?: "red" | "blue" | "gray";
}

export interface NavGroup {
  title: string;
  items: NavItem[];
}

/* ───────────────────────────────────────────────
   PART 4 — Dashboard Types
   ─────────────────────────────────────────────── */

export interface KpiMetric {
  label: string;
  value: number;
  change: number; // percentage, e.g. 12.5
  changeType: "up" | "down";
}

export interface TimeSeriesPoint {
  date: string;
  total: number;
  aiResolved: number;
}

export interface DistributionItem {
  name: string;
  count: number;
}

export interface AlertItem {
  id: string;
  message: string;
  severity: "warning" | "critical";
  time: string;
}

export interface ActivityItem {
  id: string;
  type: string;
  customerName: string;
  avatar?: string;
  time: string;
}

/* ───────────────────────────────────────────────
   PART 5 — Knowledge Base Types
   ─────────────────────────────────────────────── */

export type DocumentStatus = "processing" | "ready" | "failed";

export type DocumentType = "pdf" | "md" | "txt" | "json";

export interface KnowledgeDocument {
  id: string;
  name: string;
  type: DocumentType;
  sizeBytes: number;
  chunks: number;
  status: DocumentStatus;
  uploadedAt: string;
}

export interface KnowledgeStats {
  totalDocuments: number;
  totalChunks: number;
  lastUpdated: string;
  avgSimilarity: number;
}
