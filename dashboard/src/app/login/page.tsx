"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/Toast";

export default function LoginPage() {
  const router = useRouter();
  const { user, status, login } = useAuth();
  const { toast } = useToast();
  const [apiKey, setApiKey] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (status === "authenticated") {
      router.push("/");
    }
  }, [status, router]);

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!apiKey.trim()) return;
    setLoading(true);

    try {
      await login(apiKey.trim());
      toast("success", "Signed in successfully.");
      router.push("/");
    } catch (error) {
      toast("error", error instanceof Error ? error.message : "Unable to sign in.");
    } finally {
      setLoading(false);
    }
  };

  if (status === "authenticated" && user) {
    return (
      <div className="max-w-xl mx-auto rounded-4xl border border-border bg-surface p-10 text-center">
        <h1 className="text-3xl font-bold text-slate-100">Already signed in</h1>
        <p className="mt-3 text-slate-400">You are signed in as {user.email}. Redirecting…</p>
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto fade-in space-y-6">
      <div className="rounded-4xl border border-border bg-surface p-10">
        <h1 className="text-3xl font-bold text-slate-100">Sign in</h1>
        <p className="mt-2 text-slate-400">Enter your AI Video Studio API key to access your account.</p>

        <form className="mt-8 space-y-6" onSubmit={handleSubmit}>
          <div>
            <label className="block text-sm font-semibold text-slate-300 mb-2">API Key</label>
            <input
              type="password"
              value={apiKey}
              onChange={(event) => setApiKey(event.target.value)}
              placeholder="aivg_..."
              className="w-full rounded-3xl border border-border bg-slate-950/80 px-4 py-3 text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-accent focus:ring-1 focus:ring-accent/30"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center justify-center rounded-3xl bg-accent px-6 py-3 text-sm font-semibold text-white transition hover:bg-accent-dim disabled:opacity-50"
          >
            {loading ? "Signing in…" : "Sign in"}
          </button>
        </form>

        <div className="mt-8 text-sm text-slate-400">
          <p>Don't have an API key yet? <a href="/signup" className="text-accent hover:text-accent-light">Create a new account</a>.</p>
        </div>
      </div>
    </div>
  );
}
