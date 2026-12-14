"use client";

import { useEffect, useMemo, useState } from "react";
import { FileCode, FileJson, FileText, Search } from "lucide-react";

import { getKB, searchKB, type KBSearchResult } from "@/lib/api/client";
import { cn } from "@/lib/utils";

type KBDoc = {
  id: string;
  name: string;
  type: string;
  size_bytes: number;
  chunks: number;
  status: string;
};

function formatBytes(n: number) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

function FileIcon({ type }: { type: string }) {
  const cls = "h-4 w-4 shrink-0";
  if (type === "md") return <FileCode className={cn(cls, "text-brand-700")} />;
  if (type === "json") return <FileJson className={cn(cls, "text-warning-600")} />;
  return <FileText className={cn(cls, "text-neutral-400")} />;
}

function StatCard({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-lg border border-neutral-200 bg-white p-3">
      <p className="text-[10px] font-medium uppercase tracking-wider text-neutral-400">{label}</p>
      <p className="mt-1 text-lg font-medium text-neutral-900">{value}</p>
    </div>
  );
}

export default function KnowledgePage() {
  const [docs, setDocs] = useState<KBDoc[]>([]);
  const [stats, setStats] = useState<{ total_documents?: number; total_chunks?: number; last_updated?: string }>({});
  const [keywordCount, setKeywordCount] = useState(0);
  const [query, setQuery] = useState("退款 修改配置 自动续费");
  const [results, setResults] = useState<KBSearchResult[]>([]);
  const [loading, setLoading] = useState(true);
  const [searching, setSearching] = useState(true);

  useEffect(() => {
    let cancelled = false;
    getKB()
      .then((res) => {
        if (cancelled) return;
        setDocs((res.documents ?? []) as KBDoc[]);
        setStats(res.stats ?? {});
        setKeywordCount(Object.keys(res.keyword_rules ?? {}).length);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    searchKB(query)
      .then((res) => {
        if (!cancelled) setResults(res.results);
      })
      .finally(() => {
        if (!cancelled) setSearching(false);
      });
    return () => {
      cancelled = true;
    };
  }, [query]);

  const readyDocs = useMemo(() => docs.filter((doc) => doc.status === "ready").length, [docs]);

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-neutral-200 bg-white px-6 py-4">
        <div className="mx-auto max-w-[980px]">
          <h1 className="text-base font-semibold text-neutral-900">Knowledge base</h1>
          <p className="mt-0.5 text-xs text-neutral-500">
            Real KB inventory, chunk build status, and live lexical RAG retrieval.
          </p>
        </div>
      </div>

      <div className="flex-1 overflow-auto px-6 py-6">
        <div className="mx-auto max-w-[980px] space-y-6">
          <div className="grid grid-cols-4 gap-3">
            <StatCard label="Total documents" value={stats.total_documents ?? 0} />
            <StatCard label="Ready documents" value={readyDocs} />
            <StatCard label="Total chunks" value={stats.total_chunks ?? 0} />
            <StatCard label="Keyword rules" value={keywordCount} />
          </div>

          <div className="rounded-xl border border-brand-100 bg-brand-50 p-4">
            <p className="text-sm font-medium text-brand-700">RAG build status</p>
            <p className="mt-1 text-xs leading-5 text-neutral-700">
              The system now chunks local KB files under <code>docs/demo_data/kb</code> and ranks relevant chunks
              by lexical overlap. This is a real offline RAG path, not a mock document list.
            </p>
          </div>

          <div className="rounded-lg border border-neutral-200 bg-white">
            <div className="flex items-center gap-3 border-b border-neutral-200 bg-neutral-50 px-4 py-2 text-[10px] font-semibold uppercase tracking-wider text-neutral-400">
              <span className="flex-1">Name</span>
              <span className="w-16 text-right">Type</span>
              <span className="w-16 text-right">Size</span>
              <span className="w-12 text-right">Chunks</span>
              <span className="w-16 text-right">Status</span>
            </div>
            {loading ? (
              <div className="px-4 py-6 text-sm text-neutral-500">Loading knowledge documents...</div>
            ) : (
              docs.map((doc) => (
                <div key={doc.id} className="flex items-center gap-3 border-b border-neutral-100 px-4 py-3 last:border-0">
                  <FileIcon type={doc.type} />
                  <span className="flex-1 truncate text-sm text-neutral-700">{doc.name}</span>
                  <span className="w-16 text-right text-xs uppercase text-neutral-500">{doc.type}</span>
                  <span className="w-16 text-right text-xs text-neutral-500">{formatBytes(doc.size_bytes)}</span>
                  <span className="w-12 text-right text-xs text-neutral-500">{doc.chunks}</span>
                  <span className="w-16 text-right text-xs text-success-600">{doc.status}</span>
                </div>
              ))
            )}
          </div>

          <div className="rounded-lg border border-neutral-200 bg-white p-4">
            <div className="flex items-center gap-2">
              <Search className="h-4 w-4 text-neutral-400" />
              <div>
                <h2 className="text-sm font-semibold text-neutral-900">RAG search</h2>
                <p className="text-xs text-neutral-500">
                  Search the chunk index the same way reply generation and rule enrichment now do.
                </p>
              </div>
            </div>

            <textarea
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="mt-4 w-full resize-none rounded-lg border border-neutral-200 bg-neutral-50 p-3 text-sm text-neutral-800 outline-none focus:border-brand-500"
              style={{ minHeight: "88px" }}
            />

            <div className="mt-4 space-y-3">
              {searching ? (
                <div className="text-sm text-neutral-500">Searching KB chunks...</div>
              ) : results.length > 0 ? (
                results.map((item) => (
                  <div key={item.chunk_id} className="rounded-lg border border-neutral-200 bg-neutral-50 p-3">
                    <div className="flex items-center justify-between gap-3">
                      <p className="text-sm font-medium text-neutral-900">{item.file_name}</p>
                      <span className="rounded-full bg-white px-2 py-1 text-[10px] font-semibold text-brand-700">
                        score {Math.round(item.score * 100)}%
                      </span>
                    </div>
                    <p className="mt-2 text-xs leading-5 text-neutral-600">{item.content}</p>
                    <p className="mt-2 text-[11px] text-neutral-500">
                      Matched terms: {item.matched_terms.join(", ") || "none"}
                    </p>
                  </div>
                ))
              ) : (
                <div className="text-sm text-neutral-500">No KB chunks matched this query.</div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
