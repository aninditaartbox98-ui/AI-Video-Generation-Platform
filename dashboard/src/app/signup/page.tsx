"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/Toast";
import { Copy, CheckCircle2 } from "lucide-react";

export default function SignupPage() {
  const router = useRouter();
  const { signup } = useAuth();
  const { toast } = useToast();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [rawKey, setRawKey] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!name.trim() || !email.trim()) return;
    setLoading(true);

    try {
      const { raw_key } = await signup(name.trim(), email.trim());
      setRawKey(raw_key);
      toast("success", "Account created. Copy your API key before continuing.");
      // No auto-redirect — user must explicitly click Continue after copying the key
    } catch (error) {
      toast("error", error instanceof Error ? error.message : "Unable to create account.");
    } finally {
      setLoading(false);
    }
  };

  const copyKey = () => {
    if (!rawKey) return;
    navigator.clipboard.writeText(rawKey);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="max-w-2xl mx-auto fade-in space-y-6">
      <div className="rounded-4xl border border-border bg-surface p-10">
        <h1 className="text-3xl font-bold text-slate-100">Create your account</h1>
        <p className="mt-2 text-slate-400">Sign up and start generating AI videos with your own API key.</p>

        {!rawKey ? (
          <form className="mt-8 space-y-6" onSubmit={handleSubmit}>
            <div>
              <label className="block text-sm font-semibold text-slate-300 mb-2">Name</label>
              <input
                type="text"
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="Your name"
                className="w-full rounded-3xl border border-border bg-slate-950/80 px-4 py-3 text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-accent focus:ring-1 focus:ring-accent/30"
              />
            </div>
            <div>
              <label className="block text-sm font-semibold text-slate-300 mb-2">Email</label>
              <input
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-3xl border border-border bg-slate-950/80 px-4 py-3 text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-accent focus:ring-1 focus:ring-accent/30"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center justify-center rounded-3xl bg-accent px-6 py-3 text-sm font-semibold text-white transition hover:bg-accent-dim disabled:opacity-50"
            >
              {loading ? "Creating account…" : "Create account"}
            </button>
          </form>
        ) : (
          <div className="mt-8 space-y-5">
            {/* Key display */}
            <div className="rounded-3xl border border-emerald-500/20 bg-emerald-950/20 p-5">
              <p className="text-sm font-semibold text-emerald-300 mb-1">Your API key</p>
              <p className="text-xs text-slate-400 mb-3">
                ⚠ Copy this key now — it will <strong>not</strong> be shown again.
              </p>
              <div className="flex items-center gap-3 bg-slate-950/60 rounded-2xl px-4 py-3 border border-emerald-500/10">
                <code className="flex-1 font-mono text-sm text-emerald-300 break-all">{rawKey}</code>
                <button
                  onClick={copyKey}
                  className="shrink-0 text-emerald-400 hover:text-emerald-300 transition"
                  title="Copy to clipboard"
                >
                  {copied
                    ? <CheckCircle2 className="w-5 h-5" />
                    : <Copy className="w-5 h-5" />
                  }
                </button>
              </div>
            </div>

            {/* Continue button — user must click, no auto-redirect */}
            <button
              onClick={() => router.push("/")}
              className="w-full inline-flex items-center justify-center rounded-3xl bg-accent px-6 py-3 text-sm font-semibold text-white transition hover:bg-accent-dim"
            >
              I've saved my key — Continue to dashboard
            </button>
          </div>
        )}

        <div className="mt-8 text-sm text-slate-400">
          <p>Already have an account? <a href="/login" className="text-accent hover:text-accent-light">Sign in</a>.</p>
        </div>
      </div>
    </div>
  );
}
