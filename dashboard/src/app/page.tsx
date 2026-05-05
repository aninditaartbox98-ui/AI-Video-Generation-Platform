"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { fetchJobs, fetchHealth, fetchSystemStats } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";
import { Skeleton } from "@/components/Skeleton";
import {
  Sparkles, Activity,
  AlertCircle, Film, ArrowRight, Zap,
} from "lucide-react";
import clsx from "clsx";

function StatCard({
  label, value, sub, color = "accent", loading,
}: {
  label: string; value: string | number; sub?: string;
  color?: "accent" | "emerald" | "red" | "amber"; loading?: boolean;
}) {
  const colors = {
    accent:  "from-accent/20 to-accent/5 border-accent/20",
    emerald: "from-emerald-500/20 to-emerald-500/5 border-emerald-500/20",
    red:     "from-red-500/20 to-red-500/5 border-red-500/20",
    amber:   "from-amber-500/20 to-amber-500/5 border-amber-500/20",
  };
  const textColors = {
    accent: "text-accent", emerald: "text-emerald-400",
    red: "text-red-400", amber: "text-amber-400",
  };
  return (
    <div className={clsx(
      "rounded-xl border bg-gradient-to-br p-5 transition-all hover:scale-[1.01]",
      colors[color]
    )}>
      <p className="text-xs font-semibold uppercase tracking-widest text-slate-500 mb-2">{label}</p>
      {loading ? (
        <Skeleton className="h-8 w-16 mt-1" />
      ) : (
        <p className={clsx("text-3xl font-bold", textColors[color])}>{value}</p>
      )}
      {sub && <p className="text-xs text-slate-500 mt-1">{sub}</p>}
    </div>
  );
}

function HealthDot({ status }: { status: "ok" | "error" | undefined }) {
  if (!status) return <span className="w-2 h-2 rounded-full bg-slate-600 inline-block" />;
  return (
    <span className={clsx(
      "w-2 h-2 rounded-full inline-block",
      status === "ok" ? "bg-emerald-400" : "bg-red-400"
    )} />
  );
}

export default function DashboardPage() {
  const { data: jobs, isLoading: jobsLoading, isError: jobsError } = useQuery({
    queryKey: ["jobs", 0],
    queryFn: () => fetchJobs({ limit: 5, offset: 0 }),
    refetchInterval: 5000,
    retry: 1,
  });

  const { data: health, isError: healthError } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 30_000,
    retry: false,
  });

  const { data: stats, isLoading: statsLoading, isError: statsError } = useQuery({
    queryKey: ["admin-stats"],
    queryFn: fetchSystemStats,
    refetchInterval: 15_000,
    retry: 1,
  });

  const backendDown = jobsError || statsError || healthError;

  const recentJobs = jobs?.jobs ?? [];

  return (
    <div className="space-y-8 fade-in">
      {/* Backend unreachable banner */}
      {backendDown && (
        <div className="flex items-center gap-3 bg-red-500/10 border border-red-500/30 rounded-xl px-5 py-3.5 text-sm text-red-400">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>
            Cannot reach backend at <code className="font-mono text-red-300">localhost:8001</code>.
            Make sure the backend server is running.
          </span>
        </div>
      )}

      {/* Hero */}
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight bg-gradient-to-r from-violet-400 via-purple-400 to-sky-400 bg-clip-text text-transparent">
            AI Video Generator
          </h1>
          <p className="mt-2 text-slate-400 text-sm">
            Transform any topic into a narrated multi-scene video with AI.
          </p>
        </div>
        <Link
          href="/create"
          className="flex items-center gap-2 bg-accent hover:bg-accent-dim text-white font-semibold px-5 py-2.5 rounded-xl transition-all hover:shadow-glow-accent"
        >
          <Sparkles className="w-4 h-4" />
          Create Video
        </Link>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard label="Total Jobs"   value={statsError ? "—" : (stats?.total_jobs  ?? "—")} sub="all time"          color="accent"  loading={statsLoading && !statsError} />
        <StatCard label="Completed"    value={statsError ? "—" : (stats?.done_jobs   ?? "—")} sub="successful"        color="emerald" loading={statsLoading && !statsError} />
        <StatCard label="Failed"       value={statsError ? "—" : (stats?.failed_jobs ?? "—")} sub="need attention"    color="red"     loading={statsLoading && !statsError} />
        <StatCard label="Active Now"   value={statsError ? "—" : (stats?.active_jobs ?? "—")} sub="processing"        color="amber"   loading={statsLoading && !statsError} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Recent jobs */}
        <div className="lg:col-span-2 bg-surface border border-border rounded-xl overflow-hidden">
          <div className="flex items-center justify-between px-5 py-4 border-b border-border">
            <div className="flex items-center gap-2">
              <Activity className="w-4 h-4 text-slate-400" />
              <h2 className="text-sm font-semibold text-slate-200">Recent Jobs</h2>
            </div>
            <Link href="/jobs" className="text-xs text-accent hover:text-accent-light flex items-center gap-1 transition">
              View all <ArrowRight className="w-3 h-3" />
            </Link>
          </div>

          {jobsLoading ? (
            <div className="p-4 space-y-3">
              {[...Array(4)].map((_, i) => (
                <div key={i} className="flex items-center gap-3">
                  <Skeleton className="h-3 w-16" />
                  <Skeleton className="h-3 flex-1" />
                  <Skeleton className="h-5 w-20 rounded-full" />
                </div>
              ))}
            </div>
          ) : jobsError ? (
            <div className="flex items-center gap-2 px-5 py-8 text-sm text-red-400">
              <AlertCircle className="w-4 h-4 shrink-0" />
              Backend unreachable — start the server to see jobs.
            </div>
          ) : recentJobs.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-12 text-center px-6">
              <div className="w-14 h-14 rounded-2xl bg-accent/10 flex items-center justify-center mb-4">
                <Film className="w-7 h-7 text-accent" />
              </div>
              <p className="text-slate-300 font-medium">No videos yet</p>
              <p className="text-slate-500 text-sm mt-1">Create your first AI video to get started</p>
              <Link href="/create" className="mt-4 text-sm text-accent hover:text-accent-light transition">
                Create your first video →
              </Link>
            </div>
          ) : (
            <div>
              {recentJobs.map((job) => (
                <Link
                  key={job.job_id}
                  href={`/jobs/${job.job_id}`}
                  className="flex items-center gap-4 px-5 py-3.5 border-b border-border last:border-0 hover:bg-surface-2 transition-colors group"
                >
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-slate-200 truncate capitalize group-hover:text-accent transition">
                      {job.topic}
                    </p>
                    <p className="text-xs text-slate-500 font-mono mt-0.5">{job.job_id}</p>
                  </div>
                  <StatusBadge status={job.status} />
                  {job.status === "processing" && (
                    <div className="w-20 h-1.5 bg-surface-3 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-accent rounded-full transition-all"
                        style={{ width: `${job.progress}%` }}
                      />
                    </div>
                  )}
                  <ArrowRight className="w-3.5 h-3.5 text-slate-600 group-hover:text-slate-400 transition shrink-0" />
                </Link>
              ))}
            </div>
          )}
        </div>

        {/* Right column */}
        <div className="space-y-4">
          {/* System health */}
          <div className="bg-surface border border-border rounded-xl overflow-hidden">
            <div className="px-5 py-4 border-b border-border flex items-center gap-2">
              <Zap className="w-4 h-4 text-slate-400" />
              <h2 className="text-sm font-semibold text-slate-200">System Health</h2>
            </div>
            <div className="px-5 py-3 space-y-3">
              {health ? (
                Object.entries(health.services).map(([name, svc]) => (
                  <div key={name} className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <HealthDot status={svc.status} />
                      <span className="text-sm text-slate-300 capitalize">{name}</span>
                    </div>
                    <span className={clsx(
                      "text-xs font-medium",
                      svc.status === "ok" ? "text-emerald-400" : "text-red-400"
                    )}>
                      {svc.status === "ok" ? "OK" : "Error"}
                    </span>
                  </div>
                ))
              ) : healthError ? (
                <div className="flex items-center gap-2 py-2 text-xs text-red-400">
                  <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                  Backend unreachable
                </div>
              ) : (
                <div className="space-y-3">
                  {["FFmpeg", "LLM", "TTS", "Visual"].map((s) => (
                    <div key={s} className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <Skeleton className="w-2 h-2 rounded-full" />
                        <Skeleton className="h-3 w-16" />
                      </div>
                      <Skeleton className="h-3 w-8" />
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div className="px-5 pb-4">
              <Link href="/settings" className="text-xs text-accent hover:text-accent-light transition flex items-center gap-1">
                View details <ArrowRight className="w-3 h-3" />
              </Link>
            </div>
          </div>

          {/* Quick actions */}
          <div className="bg-surface border border-border rounded-xl p-5 space-y-2">
            <h2 className="text-sm font-semibold text-slate-200 mb-3">Quick Actions</h2>
            {[
              { href: "/create", label: "New Video", icon: Sparkles, color: "text-accent" },
              { href: "/jobs",   label: "View Jobs",  icon: Activity,  color: "text-emerald-400" },
              { href: "/admin",  label: "Admin Panel", icon: AlertCircle, color: "text-amber-400" },
            ].map(({ href, label, icon: Icon, color }) => (
              <Link
                key={href}
                href={href}
                className="flex items-center gap-3 px-3 py-2.5 rounded-lg hover:bg-surface-2 transition-colors group"
              >
                <Icon className={clsx("w-4 h-4 shrink-0", color)} />
                <span className="text-sm text-slate-300 group-hover:text-slate-100 transition">{label}</span>
                <ArrowRight className="w-3.5 h-3.5 text-slate-600 group-hover:text-slate-400 ml-auto transition" />
              </Link>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
