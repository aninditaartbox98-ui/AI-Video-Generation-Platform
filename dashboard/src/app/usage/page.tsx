"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchUsage, fetchApiKeys, generateApiKey, revokeApiKey } from "@/lib/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useToast } from "@/components/Toast";
import { Skeleton } from "@/components/Skeleton";
import {
  CreditCard,
  Zap,
  Clock,
  Film,
  Key,
  Plus,
  Copy,
  CheckCircle2,
  Trash2,
} from "lucide-react";
import { useState } from "react";
import clsx from "clsx";

// In a real app this comes from auth context.
// Safe SSR: only access localStorage on the client.
const USER_ID =
  typeof window !== "undefined"
    ? (localStorage.getItem("user_id") ?? "")
    : "";

function StatCard({
  icon: Icon,
  label,
  value,
  sub,
  color = "accent",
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
        <div
          className={clsx(
            "w-9 h-9 rounded-lg flex items-center justify-center",
            color === "accent" && "bg-accent/10",
            color === "emerald" && "bg-emerald-500/10",
            color === "amber" && "bg-amber-500/10",
            color === "sky" && "bg-sky-500/10"
          )}
        >
          <Icon
            className={clsx(
              "w-4 h-4",
              color === "accent" && "text-accent",
              color === "emerald" && "text-emerald-400",
              color === "amber" && "text-amber-400",
              color === "sky" && "text-sky-400"
            )}
          />
        </div>
        <span className="text-xs font-semibold uppercase tracking-widest text-slate-500">
          {label}
        </span>
      </div>
      <p className="text-2xl font-bold text-slate-100">{value}</p>
      {sub && <p className="text-xs text-slate-500 mt-1">{sub}</p>}
    </div>
  );
}

export default function UsagePage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [newKey, setNewKey] = useState<string | null>(null);

  const { data: usage, isLoading: usageLoading } = useQuery({
    queryKey: ["usage", USER_ID],
    queryFn: () => fetchUsage(USER_ID),
    enabled: !!USER_ID,
  });

  const { data: keys, isLoading: keysLoading } = useQuery({
    queryKey: ["api-keys", USER_ID],
    queryFn: () => fetchApiKeys(USER_ID),
    enabled: !!USER_ID,
  });

  const genKeyMutation = useMutation({
    mutationFn: () => generateApiKey(USER_ID),
    onSuccess: (data) => {
      setNewKey(data.raw_key);
      toast("success", "New API key generated. Copy it now — it won't be shown again.");
      queryClient.invalidateQueries({ queryKey: ["api-keys", USER_ID] });
    },
    onError: (err: Error) => toast("error", err.message),
  });

  const revokeKeyMutation = useMutation({
    mutationFn: (keyId: string) => revokeApiKey(USER_ID, keyId),
    onSuccess: () => {
      toast("success", "API key revoked.");
      queryClient.invalidateQueries({ queryKey: ["api-keys", USER_ID] });
    },
    onError: (err: Error) => toast("error", err.message),
  });

  const copyToClipboard = (text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(id);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  if (!USER_ID) {
    return (
      <div className="max-w-2xl mx-auto">
        <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-5 text-amber-300 text-sm">
          No user ID found. Set your user_id in localStorage or configure authentication.
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-100">Usage & Credits</h1>
        <p className="mt-1 text-slate-400 text-sm">
          Your credit balance, usage history, and API keys.
        </p>
      </div>

      {/* Stats grid */}
      {usageLoading ? (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => (
            <Skeleton key={i} className="h-28" />
          ))}
        </div>
      ) : usage ? (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <StatCard
            icon={CreditCard}
            label="Credits Left"
            value={usage.credits_remaining}
            sub="available balance"
            color="emerald"
          />
          <StatCard
            icon={Zap}
            label="Credits Used"
            value={usage.credits_used}
            sub="all time"
            color="amber"
          />
          <StatCard
            icon={Film}
            label="Videos Made"
            value={usage.jobs_count}
            sub="completed jobs"
            color="accent"
          />
          <StatCard
            icon={Clock}
            label="Avg Duration"
            value={
              usage.avg_duration_seconds
                ? `${Math.round(usage.avg_duration_seconds)}s`
                : "—"
            }
            sub="per video"
            color="sky"
          />
        </div>
      ) : null}

      {/* Credit bar */}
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
                    ? (usage.credits_remaining /
                        (usage.credits_remaining + usage.credits_used)) *
                      100
                    : 0
                }%`,
              }}
            />
          </div>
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
            disabled={genKeyMutation.isPending || !USER_ID}
            className="flex items-center gap-1.5 text-xs font-semibold text-accent hover:text-accent-dim transition disabled:opacity-50"
          >
            <Plus className="w-3.5 h-3.5" />
            Generate New Key
          </button>
        </div>

        {/* New key banner */}
        {newKey && (
          <div className="mx-5 mt-4 bg-emerald-950 border border-emerald-500/30 rounded-lg p-4">
            <p className="text-xs font-semibold text-emerald-400 mb-2">
              ⚠ Copy this key now — it will not be shown again
            </p>
            <div className="flex items-center gap-2">
              <code className="flex-1 text-xs text-emerald-300 font-mono break-all">
                {newKey}
              </code>
              <button
                onClick={() => copyToClipboard(newKey, "new")}
                className="shrink-0 text-emerald-400 hover:text-emerald-300"
              >
                {copiedKey === "new" ? (
                  <CheckCircle2 className="w-4 h-4" />
                ) : (
                  <Copy className="w-4 h-4" />
                )}
              </button>
            </div>
          </div>
        )}

        <div className="px-5 pb-4">
          {keysLoading ? (
            <div className="space-y-3 pt-4">
              {[...Array(2)].map((_, i) => (
                <Skeleton key={i} className="h-12" />
              ))}
            </div>
          ) : keys && keys.length > 0 ? (
            <div className="space-y-2 pt-4">
              {keys.map((k) => (
                <div
                  key={k.key_id}
                  className="flex items-center justify-between bg-surface-2 rounded-lg px-4 py-3"
                >
                  <div>
                    <code className="text-sm font-mono text-slate-300">
                      {k.key_prefix}…
                    </code>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Created {new Date(k.created_at).toLocaleDateString()}
                      {k.last_used &&
                        ` · Last used ${new Date(k.last_used).toLocaleDateString()}`}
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
    </div>
  );
}
