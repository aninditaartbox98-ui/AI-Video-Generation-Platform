"use client";

import { useQuery } from "@tanstack/react-query";
import { fetchHealth, HealthService } from "@/lib/api";
import { CheckCircle2, XCircle, Loader2, RefreshCw, Copy, Check } from "lucide-react";
import clsx from "clsx";
import { useState } from "react";

function CopyButton({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      onClick={() => {
        navigator.clipboard.writeText(value);
        setCopied(true);
        setTimeout(() => setCopied(false), 1500);
      }}
      className="text-slate-500 hover:text-slate-300 transition"
      title="Copy to clipboard"
    >
      {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
    </button>
  );
}

function ServiceRow({ name, svc }: { name: string; svc: HealthService }) {
  const ok = svc.status === "ok";
  return (
    <div className="flex items-start gap-4 py-4 border-b border-border last:border-0">
      <div className={clsx("mt-0.5 shrink-0", ok ? "text-emerald-400" : "text-red-400")}>
        {ok ? <CheckCircle2 className="w-5 h-5" /> : <XCircle className="w-5 h-5" />}
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-sm font-semibold text-slate-200 capitalize">{name}</span>
          <span className={clsx(
            "text-xs font-medium px-2 py-0.5 rounded-full border",
            ok
              ? "text-emerald-400 bg-emerald-400/10 border-emerald-400/20"
              : "text-red-400 bg-red-400/10 border-red-400/20"
          )}>
            {ok ? "Operational" : "Error"}
          </span>
        </div>
        <p className="mt-1 text-xs text-slate-500 font-mono break-all">{svc.detail}</p>
      </div>
    </div>
  );
}

const CONFIG_SECTIONS = [
  {
    title: "Script Generation (LLM)",
    icon: "🧠",
    vars: [
      { key: "SCRIPT_LLM_PROVIDER", hint: "mock | openai | anthropic" },
      { key: "SCRIPT_LLM_API_KEY",  hint: "Your OpenAI or Anthropic API key" },
      { key: "SCRIPT_LLM_MODEL",    hint: "gpt-4o-mini | claude-3-haiku-20240307" },
    ],
  },
  {
    title: "Text-to-Speech (TTS)",
    icon: "🎙️",
    vars: [
      { key: "TTS_PROVIDER",   hint: "coqui | elevenlabs" },
      { key: "TTS_API_KEY",    hint: "ElevenLabs API key" },
      { key: "TTS_VOICE_ID",   hint: "e.g. 21m00Tcm4TlvDq8ikWAM (Rachel)" },
      { key: "TTS_MODEL",      hint: "eleven_multilingual_v2" },
    ],
  },
  {
    title: "Visual Generation",
    icon: "🖼️",
    vars: [
      { key: "VISUAL_BACKEND",       hint: "placeholder | dalle" },
      { key: "VISUAL_API_KEY",       hint: "OpenAI API key for DALL-E 3" },
      { key: "VISUAL_DALLE_SIZE",    hint: "1792x1024 | 1024x1024" },
      { key: "VISUAL_DALLE_QUALITY", hint: "standard | hd" },
    ],
  },
  {
    title: "Video Rendering",
    icon: "🎬",
    vars: [
      { key: "VIDEO_WIDTH",               hint: "1280" },
      { key: "VIDEO_HEIGHT",              hint: "720" },
      { key: "VIDEO_FPS",                 hint: "24" },
      { key: "VIDEO_TRANSITION_DURATION", hint: "0.7 (seconds, 0 = hard cuts)" },
    ],
  },
  {
    title: "Security & Limits",
    icon: "🔒",
    vars: [
      { key: "API_KEY",              hint: "Leave empty to disable auth" },
      { key: "RATE_LIMIT_PER_HOUR",  hint: "10 (0 = disabled)" },
      { key: "MAX_CONCURRENT_JOBS",  hint: "5 (0 = disabled)" },
      { key: "JOB_TTL_DAYS",         hint: "7" },
    ],
  },
];

export default function SettingsPage() {
  const { data, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 30_000,
    retry: false,
  });

  return (
    <div className="max-w-3xl space-y-6 fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Settings</h1>
          <p className="mt-1 text-slate-400 text-sm">
            System health and provider configuration reference.
          </p>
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

      {/* Health panel */}
      <div className="bg-surface border border-border rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-border flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-200">System Health</h2>
          {data && (
            <span className={clsx(
              "text-xs font-semibold px-2.5 py-1 rounded-full border",
              data.status === "ok"
                ? "text-emerald-400 bg-emerald-400/10 border-emerald-400/20"
                : "text-amber-400 bg-amber-400/10 border-amber-400/20"
            )}>
              {data.status === "ok" ? "✓ All systems operational" : "⚠ Degraded"}
            </span>
          )}
        </div>
        <div className="px-5">
          {isLoading ? (
            <div className="flex items-center justify-center py-10">
              <Loader2 className="w-5 h-5 animate-spin text-accent" />
            </div>
          ) : isError ? (
            <div className="py-6 text-sm text-red-400 flex items-center gap-2">
              <XCircle className="w-4 h-4" />
              Cannot reach backend. Is it running at localhost:8000?
            </div>
          ) : data ? (
            Object.entries(data.services).map(([name, svc]) => (
              <ServiceRow key={name} name={name} svc={svc} />
            ))
          ) : null}
        </div>
      </div>

      {/* Config sections */}
      {CONFIG_SECTIONS.map((section) => (
        <div key={section.title} className="bg-surface border border-border rounded-xl overflow-hidden">
          <div className="px-5 py-4 border-b border-border">
            <h2 className="text-sm font-semibold text-slate-200">
              {section.icon} {section.title}
            </h2>
          </div>
          <div className="divide-y divide-border">
            {section.vars.map(({ key, hint }) => (
              <div key={key} className="flex items-center justify-between px-5 py-3 hover:bg-surface-2 transition group">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <code className="text-sm font-mono text-accent">{key}</code>
                    <CopyButton value={key} />
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">{hint}</p>
                </div>
              </div>
            ))}
          </div>
          <div className="px-5 py-3 bg-surface-2/50 border-t border-border">
            <p className="text-xs text-slate-600">
              Set in{" "}
              <code className="text-slate-400 bg-surface px-1.5 py-0.5 rounded border border-border">
                backend/.env
              </code>
              {" "}and restart the server to apply changes.
            </p>
          </div>
        </div>
      ))}
    </div>
  );
}
