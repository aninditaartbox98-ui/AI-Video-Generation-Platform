"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { fetchSystemStats, fetchJobs, retryJob, cancelJob } from "@/lib/api";
import { Skeleton } from "@/components/Skeleton";
import { StatusBadge } from "@/components/StatusBadge";
import {
  Activity, AlertCircle, CheckCircle2, Film,
  Users, TrendingUp, RefreshCw, Clock, RotateCcw, XCircle,
} from "lucide-react";
import clsx from "clsx";
import Link from "next/link";
import { useToast } from "@/components/Toast";

function StatCard({
  icon: Icon, label, value, sub, variant = "default",
}: {
  icon: React.ElementType; label: string; value: string | number;
  sub?: string; variant?: "default" | "success" | "danger" | "warning";
}) {
  const colors = {
    default: { bg: "bg-accent/10",       text: "text-accent",       border: "border-accent/20" },
    success: { bg: "bg-emerald-500/10",   text: "text-emerald-400",  border: "border-emerald-500/20" },
    danger:  { bg: "bg-red-500/10",       text: "text-red-400",      border: "border-red-500/20" },
    warning: { bg: "bg-amber-500/10",     text: "text-amber-400",    border: "border-amber-500/20" },
  };
  const c = colors[variant];
  return (
    <div className={clsx("rounded-xl border p-5 transition-all hover:scale-[1.01]", c.bg, c.border)}>
      <div className="flex items-center gap-3 mb-3">
        <div className={clsx("w-9 h-9 rounded-lg flex items-center justify-center", c.bg)}>
          <Icon className={clsx("w-4 h-4", c.text)} />
        </div>
        <span className="text-xs font-semibold uppercase tracking-widest text-slate-500">{label}</span>
      </div>
      <p className={clsx("text-3xl font-bold", c.text)}>{value}</p>
      {sub && <p className="text-xs text-slate-500 mt-1">{sub}</p>}
    </div>
  );
}

function formatDate(iso: string) {
  return new Date(iso).toLocaleString(undefined, {
    month: "short", day: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
}

export default function AdminPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const { data: stats, isLoading: statsLoading, refetch, isFetching } = useQuery({
    queryKey: ["admin-stats"],
    queryFn: fetchSystemStats,
    refetchInterval: 10_000,
  });

  const { data: recentData, isLoading: jobsLoading } = useQuery({
    queryKey: ["jobs-admin"],
    queryFn: () => fetchJobs({ limit: 10, offset: 0 }),
    refetchInterval: 10_000,
  });

  const { data: failedData, isLoading: failedLoading } = useQuery({
    queryKey: ["jobs-failed"],
    queryFn: () => fetchJobs({ limit: 20, offset: 0, status: "failed" }),
    refetchInterval: 10_000,
  });

  const retryMutation = useMutation({
    mutationFn: (jobId: string) => retryJob(jobId),
    onSuccess: (newJob) => {
      toast("success", `Job resubmitted → ${newJob.job_id}`);
      queryClient.invalidateQueries({ queryKey: ["jobs-failed"] });
      queryClient.invalidateQueries({ queryKey: ["jobs-admin"] });
      queryClient.invalidateQueries({ queryKey: ["admin-stats"] });
    },
    onError: (err: Error) => toast("error", err.message),
  });

  const cancelMutation = useMutation({
    mutationFn: (jobId: string) => cancelJob(jobId),
    onSuccess: () => {
      toast("success", "Job cancelled.");
      queryClient.invalidateQueries({ queryKey: ["jobs-failed"] });
      queryClient.invalidateQueries({ queryKey: ["jobs-admin"] });
      queryClient.invalidateQueries({ queryKey: ["admin-stats"] });
    },
    onError: (err: Error) => toast("error", err.message),
  });

  const failurePercent = stats ? `${(stats.failure_rate * 100).toFixed(1)}%` : "—";
  const recentJobs = recentData?.jobs ?? [];
  const failedJobs = failedData?.jobs ?? [];

  return (
    <div className="space-y-6 fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Admin</h1>
          <p className="mt-1 text-slate-400 text-sm">System-wide metrics. Auto-refreshes every 10s.</p>
        </div>
        <button
          onClick={() => refetch()}
          disabled={isFetching}
          className="flex items-center gap-2 text-sm text-slate-400 hover:text-slate-200 transition px-3 py-1.5 rounded-lg border border-border hover:border-slate-500"
        >
          <RefreshCw className={clsx("w-3.5 h-3.5", isFetching && "animate-spin")} />
          Refresh
        </button>
      </div>

      {/* Stats grid */}
      {statsLoading ? (
        <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
          {[...Array(6)].map((_, i) => <Skeleton key={i} className="h-28" />)}
        </div>
      ) : stats ? (
        <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
          <StatCard icon={Film}         label="Total Jobs"   value={stats.total_jobs}   sub="all time" />
          <StatCard icon={Activity}     label="Active"       value={stats.active_jobs}  sub="processing now"  variant="warning" />
          <StatCard icon={CheckCircle2} label="Completed"    value={stats.done_jobs}    sub="successful"      variant="success" />
          <StatCard icon={AlertCircle}  label="Failed"       value={stats.failed_jobs}  sub="errors"          variant="danger" />
          <StatCard icon={TrendingUp}   label="Failure Rate" value={failurePercent}     sub="failed / total"  variant={stats.failure_rate > 0.1 ? "danger" : "success"} />
          <StatCard icon={Users}        label="Users"        value={stats.total_users}  sub="registered" />
        </div>
      ) : null}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Recent jobs table */}
        <div className="lg:col-span-2 bg-surface border border-border rounded-xl overflow-hidden">
          <div className="flex items-center justify-between px-5 py-4 border-b border-border">
            <div className="flex items-center gap-2">
              <Clock className="w-4 h-4 text-slate-400" />
              <h2 className="text-sm font-semibold text-slate-200">Recent Jobs</h2>
            </div>
            <Link href="/jobs" className="text-xs text-accent hover:text-accent-light transition">
              View all →
            </Link>
          </div>
          {jobsLoading ? (
            <div className="p-4 space-y-3">
              {[...Array(5)].map((_, i) => (
                <div key={i} className="flex items-center gap-3">
                  <Skeleton className="h-3 w-16" />
                  <Skeleton className="h-3 flex-1" />
                  <Skeleton className="h-5 w-20 rounded-full" />
                  <Skeleton className="h-3 w-24" />
                </div>
              ))}
            </div>
          ) : recentJobs.length === 0 ? (
            <div className="flex items-center justify-center py-10 text-slate-500 text-sm">
              No jobs yet.
            </div>
          ) : (
            <div>
              {recentJobs.map((job) => (
                <div
                  key={job.job_id}
                  className="flex items-center gap-4 px-5 py-3 border-b border-border last:border-0 hover:bg-surface-2 transition-colors"
                >
                  <Link href={`/jobs/${job.job_id}`} className="flex items-center gap-4 flex-1 min-w-0">
                    <code className="text-xs font-mono text-slate-500 w-20 shrink-0 truncate">
                      {job.job_id}
                    </code>
                    <span className="flex-1 text-sm text-slate-300 truncate capitalize">{job.topic}</span>
                    <StatusBadge status={job.status} />
                    <span className="text-xs text-slate-600 shrink-0 hidden sm:block">
                      {formatDate(job.created_at)}
                    </span>
                  </Link>
                  {job.status === "pending" && (
                    <button
                      onClick={() => cancelMutation.mutate(job.job_id)}
                      disabled={cancelMutation.isPending && cancelMutation.variables === job.job_id}
                      className="shrink-0 inline-flex items-center gap-1 text-xs font-medium text-red-400 hover:text-red-300 bg-red-500/10 hover:bg-red-500/20 border border-red-500/20 px-2 py-1 rounded-full transition disabled:opacity-50"
                      title="Cancel pending job"
                    >
                      <XCircle className="w-3 h-3" />
                      Cancel
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Right column */}
        <div className="space-y-4">
          {/* System load */}
          <div className="bg-surface border border-border rounded-xl p-5">
            <h2 className="text-sm font-semibold text-slate-200 mb-4">System Load</h2>
            {stats ? (
              <div className="space-y-4">
                <div>
                  <div className="flex justify-between text-xs text-slate-500 mb-1.5">
                    <span>Active jobs</span>
                    <span className="font-mono">{stats.active_jobs} / 5</span>
                  </div>
                  <div className="h-2 bg-surface-2 rounded-full overflow-hidden">
                    <div
                      className={clsx("h-full rounded-full transition-all duration-500",
                        stats.active_jobs >= 4 ? "bg-red-400" :
                        stats.active_jobs >= 2 ? "bg-amber-400" : "bg-emerald-400"
                      )}
                      style={{ width: `${Math.min((stats.active_jobs / 5) * 100, 100)}%` }}
                    />
                  </div>
                </div>
                <div>
                  <div className="flex justify-between text-xs text-slate-500 mb-1.5">
                    <span>Failure rate</span>
                    <span className="font-mono">{failurePercent}</span>
                  </div>
                  <div className="h-2 bg-surface-2 rounded-full overflow-hidden">
                    <div
                      className={clsx("h-full rounded-full transition-all duration-500",
                        stats.failure_rate > 0.2 ? "bg-red-400" :
                        stats.failure_rate > 0.05 ? "bg-amber-400" : "bg-emerald-400"
                      )}
                      style={{ width: `${Math.min(stats.failure_rate * 100, 100)}%` }}
                    />
                  </div>
                </div>
                <div>
                  <div className="flex justify-between text-xs text-slate-500 mb-1.5">
                    <span>Success rate</span>
                    <span className="font-mono text-emerald-400">
                      {stats.total_jobs > 0
                        ? `${((stats.done_jobs / stats.total_jobs) * 100).toFixed(0)}%`
                        : "—"}
                    </span>
                  </div>
                  <div className="h-2 bg-surface-2 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-emerald-400 rounded-full transition-all duration-500"
                      style={{
                        width: stats.total_jobs > 0
                          ? `${(stats.done_jobs / stats.total_jobs) * 100}%`
                          : "0%"
                      }}
                    />
                  </div>
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                {[...Array(3)].map((_, i) => <Skeleton key={i} className="h-6" />)}
              </div>
            )}
          </div>

          {/* Failed Jobs */}
          <div className="bg-surface border border-border rounded-xl overflow-hidden">
            <div className="flex items-center gap-2 px-5 py-4 border-b border-border">
              <AlertCircle className="w-4 h-4 text-red-400" />
              <h2 className="text-sm font-semibold text-slate-200">Failed Jobs</h2>
              {failedJobs.length > 0 && (
                <span className="ml-auto text-xs font-semibold text-red-400 bg-red-500/10 border border-red-500/20 px-2 py-0.5 rounded-full">
                  {failedJobs.length}
                </span>
              )}
            </div>
            {failedLoading ? (
              <div className="p-4 space-y-3">
                {[...Array(3)].map((_, i) => (
                  <div key={i} className="flex items-center gap-3">
                    <Skeleton className="h-3 w-16" />
                    <Skeleton className="h-3 flex-1" />
                  </div>
                ))}
              </div>
            ) : failedJobs.length === 0 ? (
              <div className="flex items-center justify-center py-8 text-slate-500 text-sm">
                No failed jobs
              </div>
            ) : (
              <div>
                {failedJobs.map((job) => (
                  <div
                    key={job.job_id}
                    className="px-5 py-3 border-b border-border last:border-0 hover:bg-surface-2 transition-colors"
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <Link href={`/jobs/${job.job_id}`}>
                        <code className="text-xs font-mono text-slate-500 hover:text-accent transition truncate">
                          {job.job_id}
                        </code>
                      </Link>
                      <span className="text-xs text-slate-600 shrink-0">
                        {formatDate(job.created_at)}
                      </span>
                    </div>
                    <p className="text-sm text-slate-300 capitalize truncate mb-1">{job.topic}</p>
                    {job.error && (
                      <p className="text-xs text-red-400 truncate mb-2" title={job.error}>
                        {job.error.length > 80 ? job.error.slice(0, 80) + "…" : job.error}
                      </p>
                    )}
                    {/* Action buttons */}
                    <div className="flex items-center gap-2 mt-2">
                      <button
                        onClick={() => retryMutation.mutate(job.job_id)}
                        disabled={retryMutation.isPending && retryMutation.variables === job.job_id}
                        className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:text-accent-light bg-accent/10 hover:bg-accent/20 border border-accent/20 px-2.5 py-1 rounded-full transition disabled:opacity-50"
                      >
                        <RotateCcw className="w-3 h-3" />
                        Retry
                      </button>
                      <Link
                        href={`/jobs/${job.job_id}`}
                        className="inline-flex items-center gap-1 text-xs font-medium text-slate-400 hover:text-slate-200 bg-surface border border-border px-2.5 py-1 rounded-full transition"
                      >
                        View
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Quick links */}
          <div className="bg-surface border border-border rounded-xl p-5">
            <h2 className="text-sm font-semibold text-slate-200 mb-3">Quick Links</h2>
            <div className="space-y-1">
              {[
                { href: "/jobs?status=failed", label: "Failed jobs" },
                { href: "/jobs?status=processing", label: "Active jobs" },
                { href: "/usage", label: "Usage & Credits" },
                { href: "/settings", label: "System Settings" },
              ].map(({ href, label }) => (
                <Link
                  key={href}
                  href={href}
                  className="block text-sm text-slate-400 hover:text-accent transition py-1"
                >
                  → {label}
                </Link>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
