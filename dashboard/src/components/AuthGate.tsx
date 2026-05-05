"use client";

import React from "react";
import Link from "next/link";
import { useAuth } from "@/context/AuthContext";

export function AuthGate({ children }: { children: React.ReactNode }) {
  const { status } = useAuth();

  if (status === "loading") {
    return (
      <div className="flex min-h-[480px] items-center justify-center">
        <div className="text-slate-400">Checking authentication…</div>
      </div>
    );
  }

  if (status === "unauthenticated") {
    return (
      <div className="max-w-xl mx-auto rounded-4xl border border-border bg-surface p-10 text-center">
        <p className="text-sm font-semibold uppercase tracking-[0.24em] text-slate-500 mb-4">Private studio</p>
        <h1 className="text-3xl font-bold text-slate-100 mb-3">Sign in to continue</h1>
        <p className="text-sm text-slate-400 mb-8">
          Manage your jobs, credits, and API keys from a secure account.
        </p>
        <div className="flex flex-col sm:flex-row items-center justify-center gap-3">
          <Link
            href="/login"
            className="inline-flex items-center justify-center rounded-3xl bg-accent px-6 py-3 text-sm font-semibold text-white transition hover:bg-accent-dim"
          >
            Sign in
          </Link>
          <Link
            href="/signup"
            className="inline-flex items-center justify-center rounded-3xl border border-border bg-slate-950/70 px-6 py-3 text-sm font-semibold text-slate-200 transition hover:border-accent"
          >
            Create account
          </Link>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
