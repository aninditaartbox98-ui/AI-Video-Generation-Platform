"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchJobs } from "@/lib/api";
import { JobRow } from "@/components/JobRow";
import { JobRowSkeleton } from "@/components/Skeleton";
import { RefreshCw, Search, Film, Sparkles } from "lucide-react";
import { useState, useMemo } from "react";
import Link from "next/link";
import clsx from "clsx";

const PAGE_SIZE = 20;
const STATUS_FILTERS = ["all", "pending", "processing", "done", "failed"] as const;
type StatusFilter = typeof STATUS_FILTERS[number];

const STATUS_LABELS: Record<StatusFilter, string> = {
  all: "All", pending: "Pending", processing: "Processing",
  done: "Done", failed: "Failed",
};

export default function JobsPage() {
  const [offset, setOffset] = useState(0);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [search, setSearch] = useState("");

  const { data, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ["jobs", offset, statusFilter],
    queryFn: () => fetchJobs({
      limit: PAGE_SIZE,
      offset,
      status: statusFilter === "all" ? undefined : statusFilter,
    }),
    refetchInterval: 3000,
  });

  const allJobs = data?.jobs ?? [];
  const total = data?.total ?? 0;

  // Client-side search filter (server handles status filtering)
  const filtered = useMemo(() => {
    return allJobs.filter((j) => {
      const matchSearch = !search || j.topic.toLowerCase().includes(search.toLowerCase()) || j.job_id.includes(search);
      return matchSearch;
    });
  }, [allJobs, search]);

  const totalPages = Math.ceil(total / PAGE_SIZE);
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;

  return (
    <div className="space-y-5 fade-in">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Jobs</h1>
          <p className="mt-0.5 text-slate-400 text-sm">
            {total} job{total !== 1 ? "s" : ""} total
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => refetch()}
            disabled={isFetching}
            className="flex items-center gap-1.5 text-sm text-slate-400 hover:text-slate-200 transition px-3 py-1.5 rounded-lg border border-border hover:border-slate-500"
          >
            <RefreshCw className={clsx("w-3.5 h-3.5", isFetching && "animate-spin")} />
            Refresh
          </button>
          <Link
            href="/create"
            className="flex items-center gap-1.5 text-sm bg-accent hover:bg-accent-dim text-white font-medium px-3 py-1.5 rounded-lg transition"
          >
            <Sparkles className="w-3.5 h-3.5" />
            New Video
          </Link>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-3">
        {/* Search */}
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by topic or job ID…"
            className="w-full bg-surface-2 border border-border rounded-lg pl-9 pr-4 py-2 text-sm text-slate-200 placeholder-slate-600 focus:outline-none focus:border-accent focus:ring-1 focus:ring-accent/30 transition"
          />
        </div>

        {/* Status tabs */}
        <div className="flex items-center gap-1 bg-surface-2 border border-border rounded-lg p-1">
          {STATUS_FILTERS.map((s) => (
            <button
              key={s}
              onClick={() => setStatusFilter(s)}
              className={clsx(
                "px-3 py-1 rounded-md text-xs font-medium transition-all",
                statusFilter === s
                  ? "bg-accent text-white"
                  : "text-slate-400 hover:text-slate-200"
              )}
            >
              {STATUS_LABELS[s]}
            </button>
          ))}
        </div>
      </div>

      {/* Table */}
      {isLoading ? (
        <div className="bg-surface border border-border rounded-xl overflow-hidden">
          <div className="grid grid-cols-[1fr_2fr_120px_100px_140px] gap-4 px-4 py-3 border-b border-border text-xs font-semibold uppercase tracking-widest text-slate-500">
            <span>Job ID</span><span>Topic</span><span>Status</span><span>Progress</span><span>Created</span>
          </div>
          {[...Array(5)].map((_, i) => <JobRowSkeleton key={i} />)}
        </div>
      ) : isError ? (
        <div className="bg-red-500/10 border border-red-500/30 rounded-xl px-5 py-4 text-sm text-red-400 flex items-center gap-2">
          <span className="w-1.5 h-1.5 rounded-full bg-red-400 shrink-0" />
          Failed to load jobs. Is the backend running?
        </div>
      ) : filtered.length === 0 ? (
        <div className="bg-surface border border-border rounded-xl flex flex-col items-center justify-center py-16 text-center px-6">
          <div className="w-16 h-16 rounded-2xl bg-accent/10 flex items-center justify-center mb-4">
            <Film className="w-8 h-8 text-accent" />
          </div>
          <p className="text-slate-200 font-semibold text-lg">
            {search || statusFilter !== "all" ? "No matching jobs" : "No videos yet"}
          </p>
          <p className="text-slate-500 text-sm mt-1 max-w-xs">
            {search || statusFilter !== "all"
              ? "Try adjusting your filters or search query."
              : "Create your first AI-generated video to get started."}
          </p>
          {!search && statusFilter === "all" && (
            <Link
              href="/create"
              className="mt-5 flex items-center gap-2 bg-accent hover:bg-accent-dim text-white text-sm font-semibold px-5 py-2.5 rounded-xl transition"
            >
              <Sparkles className="w-4 h-4" />
              Create your first video
            </Link>
          )}
        </div>
      ) : (
        <div className="bg-surface border border-border rounded-xl overflow-hidden">
          <div className="grid grid-cols-[1fr_2fr_120px_100px_140px] gap-4 px-4 py-3 border-b border-border text-xs font-semibold uppercase tracking-widest text-slate-500">
            <span>Job ID</span>
            <span>Topic</span>
            <span>Status</span>
            <span>Progress</span>
            <span>Created</span>
          </div>
          {filtered.map((job) => (
            <JobRow key={job.job_id} job={job} />
          ))}
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between text-sm text-slate-400">
          <span>Page {currentPage} of {totalPages}</span>
          <div className="flex gap-2">
            <button
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              disabled={offset === 0}
              className="px-3 py-1.5 bg-surface-2 border border-border rounded-lg disabled:opacity-40 hover:border-accent transition text-xs"
            >
              ← Previous
            </button>
            <button
              onClick={() => setOffset(offset + PAGE_SIZE)}
              disabled={offset + PAGE_SIZE >= total}
              className="px-3 py-1.5 bg-surface-2 border border-border rounded-lg disabled:opacity-40 hover:border-accent transition text-xs"
            >
              Next →
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
