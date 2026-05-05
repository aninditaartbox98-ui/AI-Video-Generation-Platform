"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchHealth } from "@/lib/api";
import { CheckCircle2, AlertCircle, Sparkles, LogOut } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";

const BREADCRUMBS: Record<string, string> = {
  "/":        "Dashboard",
  "/create":  "Create Video",
  "/jobs":    "Jobs",
  "/usage":   "Usage & Credits",
  "/settings":"Settings",
  "/admin":   "Admin",
};

export function TopBar() {
  const pathname = usePathname();
  const { data, isError: healthError } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 30_000,
    retry: false,
  });

  const status = data?.status;
  const router = useRouter();
  const { user, status: authStatus, logout } = useAuth();

  const base = "/" + pathname.split("/")[1];
  const label = BREADCRUMBS[base] ?? "Page";
  const isJobDetail = pathname.startsWith("/jobs/") && pathname !== "/jobs";

  return (
    <header className="h-14 shrink-0 bg-surface border-b border-border flex items-center justify-between px-4 md:px-6 gap-4">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-sm min-w-0">
        <Link href="/" className="text-slate-500 hover:text-slate-300 transition shrink-0">
          Dashboard
        </Link>
        {label !== "Dashboard" && (
          <>
            <span className="text-slate-700">/</span>
            {isJobDetail ? (
              <>
                <Link href="/jobs" className="text-slate-500 hover:text-slate-300 transition">
                  Jobs
                </Link>
                <span className="text-slate-700">/</span>
                <span className="text-slate-300 font-medium truncate max-w-[120px]">
                  {pathname.split("/").pop()}
                </span>
              </>
            ) : (
              <span className="text-slate-200 font-medium">{label}</span>
            )}
          </>
        )}
      </div>

      <div className="flex items-center gap-3 shrink-0">
        {/* Quick create */}
        <Link
          href="/create"
          className="hidden sm:flex items-center gap-1.5 text-xs font-semibold text-accent hover:text-accent-light transition"
        >
          <Sparkles className="w-3.5 h-3.5" />
          New Video
        </Link>

        {/* Auth */}
        {authStatus === "authenticated" && user ? (
          <button
            type="button"
            onClick={async () => {
              await logout();
              router.push("/login");
            }}
            className="inline-flex items-center gap-2 rounded-full border border-border bg-surface-2 px-3 py-1 text-xs font-semibold text-slate-200 hover:border-accent hover:text-accent transition"
          >
            <span>{user.name}</span>
            <LogOut className="w-3.5 h-3.5" />
          </button>
        ) : authStatus === "loading" ? (
          <span className="inline-flex items-center gap-2 rounded-full border border-border bg-surface-2 px-3 py-1 text-xs font-semibold text-slate-500">
            Checking auth…
          </span>
        ) : (
          <Link
            href="/login"
            className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface-2 px-3 py-1 text-xs font-semibold text-accent hover:border-accent hover:text-accent-light transition"
          >
            Sign in
          </Link>
        )}

        {/* System status */}
        {status === "ok" ? (
          <span className="flex items-center gap-1.5 text-xs font-medium text-emerald-400 bg-emerald-400/10 border border-emerald-400/20 px-2.5 py-1 rounded-full">
            <CheckCircle2 className="w-3 h-3" />
            <span className="hidden sm:inline">Operational</span>
          </span>
        ) : status === "degraded" ? (
          <span className="flex items-center gap-1.5 text-xs font-medium text-amber-400 bg-amber-400/10 border border-amber-400/20 px-2.5 py-1 rounded-full">
            <AlertCircle className="w-3 h-3" />
            <span className="hidden sm:inline">Degraded</span>
          </span>
        ) : healthError ? (
          <span className="flex items-center gap-1.5 text-xs font-medium text-red-400 bg-red-400/10 border border-red-400/20 px-2.5 py-1 rounded-full">
            <AlertCircle className="w-3 h-3" />
            <span className="hidden sm:inline">Offline</span>
          </span>
        ) : (
          <span className="flex items-center gap-1.5 text-xs font-medium text-slate-500 bg-surface-2 border border-border px-2.5 py-1 rounded-full">
            <span className="w-1.5 h-1.5 rounded-full bg-slate-500 animate-pulse" />
            <span className="hidden sm:inline">Checking…</span>
          </span>
        )}
      </div>
    </header>
  );
}
