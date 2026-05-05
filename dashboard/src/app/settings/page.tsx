"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { fetchHealth, fetchConfig, updateConfig, HealthService } from "@/lib/api";
import {
  CheckCircle2, XCircle, Loader2, RefreshCw, Copy, Check,
  Settings2, Save, AlertCircle,
} from "lucide-react";
import clsx from "clsx";
import { useState, useEffect } from "react";
import { useToast } from "@/components/Toast";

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

/** Extract the first word (provider name) from a health detail string. */
function parseProvider(detail: string): string {
  if (!detail) return "unknown";
  return (detail.trim().split(/[\s,(]/)[0] ?? "unknown").toLowerCase();
}

/** Extract "ffmpeg X.Y.Z" from the ffmpeg detail string. */
function parseFfmpegVersion(detail: string): string {
  if (!detail) return "ffmpeg";
  // "ffmpeg version 8.1.1 Copyright..." → "ffmpeg 8.1.1"
  const match = detail.match(/ffmpeg\s+(?:version\s+)?(\S+)/i);
  if (match) return `ffmpeg ${match[1]}`;
  return "ffmpeg";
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
      { key: "TTS_PROVIDER",   hint: "silent | gtts | coqui | elevenlabs" },
      { key: "TTS_API_KEY",    hint: "ElevenLabs API key (only for elevenlabs)" },
      { key: "TTS_VOICE_ID",   hint: "ElevenLabs voice ID, e.g. 21m00Tcm4TlvDq8ikWAM (Rachel)" },
      { key: "TTS_MODEL",      hint: "eleven_multilingual_v2 | eleven_monolingual_v1" },
    ],
  },
  {
    title: "Visual Generation",
    icon: "🖼️",
    vars: [
      { key: "VISUAL_BACKEND",       hint: "placeholder | pollinations | dalle" },
      { key: "VISUAL_API_KEY",       hint: "OpenAI API key (only for dalle)" },
      { key: "VISUAL_DALLE_SIZE",    hint: "1792x1024 | 1024x1024 | 1024x1792" },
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

// Quick config presets — copy-paste ready .env snippets
const QUICK_CONFIGS = [
  {
    label: "Free (no API keys)",
    desc: "Google TTS + Pollinations AI + Mock script",
    snippet: `TTS_PROVIDER=gtts\nVISUAL_BACKEND=pollinations\nSCRIPT_LLM_PROVIDER=mock`,
  },
  {
    label: "OpenAI (script + images)",
    desc: "GPT-4o-mini script + DALL-E 3 images + Google TTS",
    snippet: `TTS_PROVIDER=gtts\nVISUAL_BACKEND=dalle\nVISUAL_API_KEY=sk-...\nSCRIPT_LLM_PROVIDER=openai\nSCRIPT_LLM_API_KEY=sk-...`,
  },
  {
    label: "Full production",
    desc: "OpenAI script + DALL-E 3 + ElevenLabs voice",
    snippet: `TTS_PROVIDER=elevenlabs\nTTS_API_KEY=your_elevenlabs_key\nTTS_VOICE_ID=21m00Tcm4TlvDq8ikWAM\nVISUAL_BACKEND=dalle\nVISUAL_API_KEY=sk-...\nSCRIPT_LLM_PROVIDER=openai\nSCRIPT_LLM_API_KEY=sk-...`,
  },
];

export default function SettingsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const { data, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 30_000,
    retry: false,
  });

  const { data: configData, isLoading: configLoading } = useQuery({
    queryKey: ["config"],
    queryFn: fetchConfig,
    retry: false,
  });

  // Local editable state — initialised from live config, tracks unsaved changes
  const [ttsProvider, setTtsProvider] = useState("");
  const [llmProvider, setLlmProvider] = useState("");
  const [visualBackend, setVisualBackend] = useState("");
  const [isDirty, setIsDirty] = useState(false);

  // Sync local state when config loads
  useEffect(() => {
    if (configData) {
      setTtsProvider(configData.tts_provider);
      setLlmProvider(configData.llm_provider);
      setVisualBackend(configData.visual_backend);
      setIsDirty(false);
    }
  }, [configData]);

  const saveMutation = useMutation({
    mutationFn: () => updateConfig({
      tts_provider: ttsProvider,
      llm_provider: llmProvider,
      visual_backend: visualBackend,
    }),
    onSuccess: (result) => {
      toast("success", "Configuration saved. Changes are active immediately.");
      setIsDirty(false);
      // Refresh health + config to reflect new state
      queryClient.invalidateQueries({ queryKey: ["health"] });
      queryClient.invalidateQueries({ queryKey: ["config"] });
    },
    onError: (err: Error) => {
      toast("error", `Save failed: ${err.message}`);
      // On error, reset local state back to last known good config
      if (configData) {
        setTtsProvider(configData.tts_provider);
        setLlmProvider(configData.llm_provider);
        setVisualBackend(configData.visual_backend);
        setIsDirty(false);
      }
    },
  });

  const handleDiscard = () => {
    if (configData) {
      setTtsProvider(configData.tts_provider);
      setLlmProvider(configData.llm_provider);
      setVisualBackend(configData.visual_backend);
      setIsDirty(false);
    }
  };

  const [copiedSnippet, setCopiedSnippet] = useState<string | null>(null);

  const copySnippet = (label: string, snippet: string) => {
    navigator.clipboard.writeText(snippet);
    setCopiedSnippet(label);
    setTimeout(() => setCopiedSnippet(null), 2000);
  };

  // Parse live provider values from health endpoint
  const activeConfig = data
    ? [
        {
          label: "LLM Provider",
          value: parseProvider(data.services.llm.detail),
          detail: data.services.llm.detail,
          ok: data.services.llm.status === "ok",
        },
        {
          label: "TTS Provider",
          value: parseProvider(data.services.tts.detail),
          detail: data.services.tts.detail,
          ok: data.services.tts.status === "ok",
        },
        {
          label: "Visual Backend",
          value: parseProvider(data.services.visual.detail),
          detail: data.services.visual.detail,
          ok: data.services.visual.status === "ok",
        },
        {
          label: "FFmpeg",
          value: parseFfmpegVersion(data.services.ffmpeg.detail),
          detail: data.services.ffmpeg.detail,
          ok: data.services.ffmpeg.status === "ok",
        },
      ]
    : null;

  return (
    <div className="max-w-3xl space-y-6 fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Settings</h1>
          <p className="mt-1 text-slate-400 text-sm">
            System health and provider configuration.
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
              <XCircle className="w-4 h-4 shrink-0" />
              Cannot reach backend. Is it running at localhost:8001?
            </div>
          ) : data ? (
            Object.entries(data.services).map(([name, svc]) => (
              <ServiceRow key={name} name={name} svc={svc} />
            ))
          ) : null}
        </div>
      </div>

      {/* Live Provider Editor */}
      <div className="bg-surface border border-border rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-border flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Settings2 className="w-4 h-4 text-slate-400" />
            <h2 className="text-sm font-semibold text-slate-200">Provider Configuration</h2>
          </div>
          {isDirty && (
            <span className="text-xs text-amber-400 bg-amber-400/10 border border-amber-400/20 px-2.5 py-1 rounded-full">
              Unsaved changes
            </span>
          )}
        </div>

        {configLoading ? (
          <div className="flex items-center justify-center py-8">
            <Loader2 className="w-5 h-5 animate-spin text-accent" />
          </div>
        ) : !configData ? (
          <div className="px-5 py-6 text-sm text-red-400 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            Cannot load config. Is the backend running?
          </div>
        ) : (
          <div className="divide-y divide-border">
            {/* TTS Provider */}
            <div className="px-5 py-4 flex items-center justify-between gap-4">
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-slate-200">TTS Provider</p>
                <p className="text-xs text-slate-500 mt-0.5">Text-to-speech engine for narration</p>
              </div>
              <select
                value={ttsProvider}
                onChange={(e) => { setTtsProvider(e.target.value); setIsDirty(true); }}
                className="bg-surface-2 border border-border rounded-lg px-3 py-1.5 text-sm text-slate-200 focus:outline-none focus:border-accent transition"
              >
                <option value="silent">silent (no audio)</option>
                <option value="gtts">gtts (Google TTS, free)</option>
                <option value="coqui">coqui (local)</option>
                <option value="elevenlabs">elevenlabs (production)</option>
              </select>
            </div>

            {/* LLM Provider */}
            <div className="px-5 py-4 flex items-center justify-between gap-4">
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-slate-200">Script LLM</p>
                <p className="text-xs text-slate-500 mt-0.5">AI model for script generation</p>
              </div>
              <select
                value={llmProvider}
                onChange={(e) => { setLlmProvider(e.target.value); setIsDirty(true); }}
                className="bg-surface-2 border border-border rounded-lg px-3 py-1.5 text-sm text-slate-200 focus:outline-none focus:border-accent transition"
              >
                <option value="mock">mock (template, no API key)</option>
                <option value="openai">openai (GPT-4o-mini)</option>
                <option value="anthropic">anthropic (Claude)</option>
              </select>
            </div>

            {/* Visual Backend */}
            <div className="px-5 py-4 flex items-center justify-between gap-4">
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-slate-200">Visual Backend</p>
                <p className="text-xs text-slate-500 mt-0.5">Image generation for scene visuals</p>
              </div>
              <select
                value={visualBackend}
                onChange={(e) => { setVisualBackend(e.target.value); setIsDirty(true); }}
                className="bg-surface-2 border border-border rounded-lg px-3 py-1.5 text-sm text-slate-200 focus:outline-none focus:border-accent transition"
              >
                <option value="placeholder">placeholder (local, offline)</option>
                <option value="pollinations">pollinations (free AI, online)</option>
                <option value="dalle">dalle (DALL-E 3, paid)</option>
              </select>
            </div>

            {/* Save / Discard row */}
            <div className="px-5 py-4 flex items-center justify-between gap-4 bg-surface-2/30">
              <p className="text-xs text-slate-500">
                Changes take effect immediately for new jobs. API keys still require a manual{" "}
                <code className="text-slate-400 bg-surface px-1 rounded border border-border">.env</code> edit.
              </p>
              <div className="flex items-center gap-2 shrink-0">
                {isDirty && (
                  <button
                    onClick={handleDiscard}
                    disabled={saveMutation.isPending}
                    className="flex items-center gap-2 text-sm font-semibold px-4 py-2 rounded-lg transition text-slate-400 hover:text-slate-200 border border-border hover:border-slate-500 disabled:opacity-50"
                  >
                    Discard
                  </button>
                )}
                <button
                  onClick={() => saveMutation.mutate()}
                  disabled={!isDirty || saveMutation.isPending}
                  className={clsx(
                    "flex items-center gap-2 text-sm font-semibold px-4 py-2 rounded-lg transition",
                    isDirty && !saveMutation.isPending
                      ? "bg-accent hover:bg-accent-dim text-white"
                      : "bg-surface-2 text-slate-600 cursor-not-allowed border border-border"
                  )}
                >
                  {saveMutation.isPending ? (
                    <><Loader2 className="w-4 h-4 animate-spin" /> Saving…</>
                  ) : (
                    <><Save className="w-4 h-4" /> Save changes</>
                  )}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Active Configuration — live values from health */}
      {activeConfig && (
        <div className="bg-surface border border-border rounded-xl overflow-hidden">
          <div className="px-5 py-4 border-b border-border flex items-center gap-2">
            <Settings2 className="w-4 h-4 text-slate-400" />
            <h2 className="text-sm font-semibold text-slate-200">Active Runtime State</h2>
          </div>
          <div className="divide-y divide-border">
            {activeConfig.map(({ label, value, detail, ok }) => (
              <div key={label} className="flex items-start justify-between px-5 py-3 gap-4">
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-slate-400">{label}</p>
                  <p className="text-xs text-slate-600 font-mono mt-0.5 break-all">{detail}</p>
                </div>
                <span className={clsx(
                  "shrink-0 text-xs font-semibold font-mono px-2.5 py-1 rounded-full border",
                  ok
                    ? "bg-accent/10 border-accent/20 text-accent"
                    : "bg-red-500/10 border-red-500/20 text-red-400"
                )}>
                  {value}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Quick Config presets */}
      <div className="bg-surface border border-border rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-border">
          <h2 className="text-sm font-semibold text-slate-200">⚡ Quick Config Presets</h2>
          <p className="text-xs text-slate-500 mt-1">
            Copy a preset into <code className="text-slate-400 bg-surface-2 px-1 rounded border border-border">backend/.env</code> for full configuration including API keys.
          </p>
        </div>
        <div className="divide-y divide-border">
          {QUICK_CONFIGS.map((preset) => (
            <div key={preset.label} className="px-5 py-4 flex items-start justify-between gap-4">
              <div className="flex-1 min-w-0">
                <p className="text-sm font-semibold text-slate-200">{preset.label}</p>
                <p className="text-xs text-slate-500 mt-0.5">{preset.desc}</p>
                <pre className="mt-2 text-xs text-slate-400 font-mono bg-surface-2 border border-border rounded-lg px-3 py-2 overflow-x-auto whitespace-pre-wrap break-all">
                  {preset.snippet}
                </pre>
              </div>
              <button
                onClick={() => copySnippet(preset.label, preset.snippet)}
                className="shrink-0 flex items-center gap-1.5 text-xs font-semibold text-accent hover:text-accent-light transition mt-0.5"
                title="Copy to clipboard"
              >
                {copiedSnippet === preset.label
                  ? <><Check className="w-3.5 h-3.5 text-emerald-400" /> Copied</>
                  : <><Copy className="w-3.5 h-3.5" /> Copy</>
                }
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* Config reference sections */}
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
