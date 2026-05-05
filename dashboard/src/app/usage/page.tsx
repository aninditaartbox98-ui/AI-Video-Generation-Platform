"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  fetchCurrentUsage,
  fetchCurrentApiKeys,
  generateCurrentApiKey,
  revokeCurrentApiKey,
  fetchJobs,
} from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/Toast";
import { Skeleton } from "@/components/Skeleton";
import {
  CreditCard, Zap, Clock, Film, Key, Plus,
  Copy, CheckCircle2, Trash2, BarChart2, Info,
} from "lucide-react";
import { useState } from "react";
import clsx from "clsx";
import Link from "next/link";

function StatCard({
  icon: Icon, label, value, sub, color = "accent",
}: {
  icon: React.ElementType;
  label: string;
  value: string | number;
  sub?: string;
  color?: string;
}) {
  return (
    <div className="bg-surface border border-border rounded-xl p-5">
      <div className="flex items-center gap-3 mb-3">
        <div className={clsx(
          "w-9 h-9 rounded-lg flex items-center justify-center",
          color === "accent"  && "bg-accent/10",
          color === "emerald" && "bg-emerald-500/10",
          color === "amber"   && "bg-amber-500/10",
          color === "sky"     && "bg-sky-500/10",
        )}>
          <Icon className={clsx(
            "w-4 h-4",
            color === "accent"  && "text-accent",
            color === "emerald" && "text-emerald-400",
            color === "amber"   && "text-amber-400",
            color === "sky"     && "text-sky-400",
          )} />
        </div>
        <span className="text-xs font-semibold uppercase tracking-widest text-slate-500">{label}</span>
      </div>
      <p className="text-2xl font-bold text-slate-100">{value}</p>
      {sub && <p className="text-xs text-slate-500 mt-1">{sub}</p>}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Authenticated section — credits, API keys, per-user usage
// ---------------------------------------------------------------------------

function AuthenticatedUsage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [newKey, setNewKey] = useState<string | null>(null);

  const { data: usage, isLoading: usageLoading } = useQuery({
    queryKey: ["usage"],
    queryFn: fetchCurrentUsage,
  });

  const { data: keys, isLoading: keysLoading } = useQuery({
    queryKey: ["api-keys"],
    queryFn: fetchCurrentApiKeys,
  });

  const genKeyMutation = useMutation({
    mutationFn: generateCurrentApiKey,
    onSuccess: (data) => {
      setNewKey(data.raw_key);
      toast("success", "New API key generated. Copy it now — it won't be shown again.");
      queryClient.invalidateQueries({ queryKey: ["api-keys"] });
    },
    onError: (err: Error) => toast("error", err.message),
  });

  const revokeKeyMutation = useMutation({
    mutationFn: (keyId: string) => revokeCurrentApiKey(keyId),
    onSuccess: () => {
      toast("success", "API key revoked.");
      queryClient.invalidateQueries({ queryKey: ["api-keys"] });
    },
    onError: (err: Error) => toast("error", err.message),
  });

  const copyToClipboard = (text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(id);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  // Avg duration: backend doesn't track this yet — show a clear message
  const avgDuration = usage?.avg_duration_seconds != null
    ? `${Math.round(usage.avg_duration_seconds)}s`
    : "N/A";

  return (
    <>
      {/* Per-user stats */}
      {usageLoading ? (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => <Skeleton key={i} className="h-28" />)}
        </div>
      ) : usage ? (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <StatCard icon={CreditCard} label="Credits Left"  value={usage.credits_remaining} sub="available balance" color="emerald" />
          <StatCard icon={Zap}        label="Credits Used"  value={usage.credits_used}       sub="all time"          color="amber" />
          <StatCard icon={Film}       label="Videos Made"   value={usage.jobs_count}          sub="completed jobs"    color="accent" />
          <StatCard icon={Clock}      label="Avg Duration"  value={avgDuration}               sub="not yet tracked"   color="sky" />
        </div>
      ) : null}

      {/* Credit balance bar */}
      {usage && (
        <div className="bg-surface border border-border rounded-xl p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-slate-200">Credit Balance</h2>
            <span className="text-sm text-slate-400">
              {usage.credits_remaining} / {usage.credits_remaining + usage.credits_used}
            </span>
          </div>
          <div className="h-3 bg-surface-2 rounded-full overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-accent to-emerald-400 rounded-full transition-all"
              style={{
                width: `${
                  usage.credits_remaining + usage.credits_used > 0
                    ? (usage.credits_remaining / (usage.credits_remaining + usage.credits_used)) * 100
                    : 0
                }%`,
              }}
            />
          </div>
          <p className="text-xs text-slate-500 mt-2">
            Each video scene costs 10 credits. New accounts start with 100 credits.
          </p>
        </div>
      )}

      {/* API Keys */}
      <div className="bg-surface border border-border rounded-xl overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-border">
          <div className="flex items-center gap-2">
            <Key className="w-4 h-4 text-slate-400" />
            <h2 className="text-sm font-semibold text-slate-200">API Keys</h2>
          </div>
          <button
            onClick={() => genKeyMutation.mutate()}
            disabled={genKeyMutation.isPending}
            className="flex items-center gap-1.5 text-xs font-semibold text-accent hover:text-accent-dim transition disabled:opacity-50"
          >
            <Plus className="w-3.5 h-3.5" />
            Generate New Key
          </button>
        </div>

        {newKey && (
          <div className="mx-5 mt-4 bg-emerald-950 border border-emerald-500/30 rounded-lg p-4">
            <p className="text-xs font-semibold text-emerald-400 mb-2">
              ⚠ Copy this key now — it will not be shown again
            </p>
            <div className="flex items-center gap-2">
              <code className="flex-1 text-xs text-emerald-300 font-mono break-all">{newKey}</code>
              <button
                onClick={() => copyToClipboard(newKey, "new")}
                className="shrink-0 text-emerald-400 hover:text-emerald-300"
              >
                {copiedKey === "new" ? <CheckCircle2 className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
              </button>
            </div>
          </div>
        )}

        <div className="px-5 pb-4">
          {keysLoading ? (
            <div className="space-y-3 pt-4">
              {[...Array(2)].map((_, i) => <Skeleton key={i} className="h-12" />)}
            </div>
          ) : keys && keys.length > 0 ? (
            <div className="space-y-2 pt-4">
              {keys.map((k) => (
                <div key={k.key_id} className="flex items-center justify-between bg-surface-2 rounded-lg px-4 py-3">
                  <div>
                    <code className="text-sm font-mono text-slate-300">{k.key_prefix}…</code>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Created {new Date(k.created_at).toLocaleDateString()}
                      {k.last_used && ` · Last used ${new Date(k.last_used).toLocaleDateString()}`}
                    </p>
                  </div>
                  <button
                    onClick={() => {
                      if (confirm("Revoke this API key? This cannot be undone.")) {
                        revokeKeyMutation.mutate(k.key_id);
                      }
                    }}
                    disabled={revokeKeyMutation.isPending}
                    className="text-slate-500 hover:text-red-400 transition disabled:opacity-40"
                    title="Revoke key"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm text-slate-500 pt-4">No API keys yet.</p>
          )}
        </div>
      </div>
    </>
  );
}

// ---------------------------------------------------------------------------
// Public credit usage chart — works without auth, reads from jobs list
// ---------------------------------------------------------------------------

function CreditUsageChart() {
  const { data: doneJobsData, isLoading } = useQuery({
    queryKey: ["jobs-done-usage"],
    queryFn: () => fetchJobs({ limit: 50, offset: 0, status: "done" }),
  });

  const doneJobs = (doneJobsData?.jobs ?? []).slice(0, 10);
  const maxCredits = Math.max(1, ...doneJobs.map((j) => j.credits_used ?? 0));

  return (
    <div className="bg-surface border border-border rounded-xl overflow-hidden">
      <div className="flex items-center gap-2 px-5 py-4 border-b border-border">
        <BarChart2 className="w-4 h-4 text-slate-400" />
        <h2 className="text-sm font-semibold text-slate-200">Credit Usage by Video</h2>
      </div>

      {isLoading ? (
        <div className="p-5"><Skeleton className="h-32" /></div>
      ) : doneJobs.length === 0 ? (
        <div className="flex items-center justify-center py-10 text-slate-500 text-sm">
          No completed videos yet
        </div>
      ) : (
        <div className="p-5 space-y-5">
          {/* Bar chart */}
          <div className="flex items-end gap-2 h-32">
            {doneJobs.map((job) => {
              const credits = job.credits_used ?? 0;
              const heightPct = maxCredits > 0 ? (credits / maxCredits) * 100 : 0;
              const label = job.topic.length > 12 ? job.topic.slice(0, 12) + "…" : job.topic;
              return (
                <div
                  key={job.job_id}
                  className="flex-1 flex flex-col items-center gap-1 min-w-0"
                  title={`${job.topic}: ${credits} credits`}
                >
                  <span className="text-xs text-slate-500 font-mono">{credits || "—"}</span>
                  <div className="w-full flex items-end" style={{ height: "80px" }}>
                    <div
                      className="w-full bg-accent/70 hover:bg-accent rounded-t transition-all"
                      style={{ height: `${Math.max(heightPct, credits > 0 ? 4 : 0)}%` }}
                    />
                  </div>
                  <span className="text-xs text-slate-500 truncate w-full text-center" title={job.topic}>
                    {label}
                  </span>
                </div>
              );
            })}
          </div>

          {/* Cost per video list */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-widest text-slate-500 mb-2">
              Cost per video
            </h3>
            <div className="space-y-1">
              {doneJobs.map((job) => (
                <div key={job.job_id} className="flex items-center justify-between py-1.5 border-b border-border last:border-0">
                  <span className="text-sm text-slate-300 capitalize truncate flex-1 mr-4">{job.topic}</span>
                  <span className="text-xs text-amber-400 font-mono shrink-0 mr-4">
                    {job.credits_used != null ? `${job.credits_used} cr` : "—"}
                  </span>
                  <span className="text-xs text-slate-600 shrink-0">
                    {new Date(job.created_at).toLocaleDateString()}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Public stats — job counts without auth
// ---------------------------------------------------------------------------

function PublicJobStats() {
  const { data: allJobs, isLoading: allLoading } = useQuery({
    queryKey: ["jobs-public-stats"],
    queryFn: () => fetchJobs({ limit: 1, offset: 0 }),
  });
  const { data: doneJobs, isLoading: doneLoading } = useQuery({
    queryKey: ["jobs-done-count"],
    queryFn: () => fetchJobs({ limit: 1, offset: 0, status: "done" }),
  });

  const loading = allLoading || doneLoading;

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
      {loading ? (
        [...Array(4)].map((_, i) => <Skeleton key={i} className="h-28" />)
      ) : (
        <>
          <StatCard icon={Film}       label="Total Jobs"   value={allJobs?.total ?? "—"}  sub="all time"       color="accent" />
          <StatCard icon={CheckCircle2} label="Completed"  value={doneJobs?.total ?? "—"} sub="successful"     color="emerald" />
          <StatCard icon={CreditCard} label="Credits"      value="—"                       sub="sign in to view" color="amber" />
          <StatCard icon={Clock}      label="Avg Duration" value="—"                       sub="sign in to view" color="sky" />
        </>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Page root — no AuthGate, graceful degradation
// ---------------------------------------------------------------------------

export default function UsagePage() {
  const { user, status } = useAuth();
  const isAuthenticated = status === "authenticated" && !!user;
  const isLoading = status === "loading";

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-100">Usage & Credits</h1>
        <p className="mt-1 text-slate-400 text-sm">
          {isAuthenticated
            ? `Signed in as ${user.email}`
            : "Credit balance, usage history, and API keys."}
        </p>
      </div>

      {/* Auth loading state */}
      {isLoading ? (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => <Skeleton key={i} className="h-28" />)}
        </div>
      ) : isAuthenticated ? (
        <AuthenticatedUsage />
      ) : (
        <>
          {/* Unauthenticated: show public job stats + sign-in prompt */}
          <div className="flex items-start gap-3 bg-accent/5 border border-accent/20 rounded-xl px-5 py-4 text-sm text-slate-300">
            <Info className="w-4 h-4 text-accent shrink-0 mt-0.5" />
            <span>
              Sign in to see your credit balance and API keys.{" "}
              <Link href="/login" className="text-accent hover:text-accent-light font-semibold transition">
                Sign in →
              </Link>
            </span>
          </div>
          <PublicJobStats />
        </>
      )}

      {/* Credit usage chart — visible to everyone */}
      <CreditUsageChart />
    </div>
  );
}
