"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Loader2, Sparkles, ChevronDown, ChevronUp,
  Wand2, Mic, Image, Zap, Info, Film, Clock, CheckCircle2,
} from "lucide-react";
import { submitJob, estimateCredits } from "@/lib/api";
import { useToast } from "@/components/Toast";
import clsx from "clsx";

const SCRIPT_STYLES = [
  { value: "cinematic",    label: "Cinematic",    desc: "Dramatic, high-impact narration" },
  { value: "storytelling", label: "Storytelling", desc: "Narrative-driven, engaging flow" },
  { value: "educational",  label: "Educational",  desc: "Clear, structured, informative" },
  { value: "motivational", label: "Motivational", desc: "Inspiring, energetic tone" },
];

const VOICE_OPTIONS = [
  { value: "rachel", label: "Rachel", desc: "Warm & professional (Female)" },
  { value: "adam",   label: "Adam",   desc: "Deep & authoritative (Male)" },
  { value: "bella",  label: "Bella",  desc: "Friendly & conversational (Female)" },
  { value: "josh",   label: "Josh",   desc: "Clear & energetic (Male)" },
];

const VISUAL_STYLES = [
  { value: "cinematic",    label: "Cinematic",    color: "from-violet-500/20 to-purple-500/20" },
  { value: "minimalist",   label: "Minimalist",   color: "from-slate-500/20 to-slate-600/20" },
  { value: "vibrant",      label: "Vibrant",      color: "from-pink-500/20 to-orange-500/20" },
  { value: "professional", label: "Professional", color: "from-sky-500/20 to-blue-500/20" },
];

function OptionCard({
  selected, onClick, children,
}: {
  selected: boolean; onClick: () => void; children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={clsx(
        "relative text-left px-4 py-3 rounded-xl border transition-all",
        selected
          ? "border-accent bg-accent/10 ring-1 ring-accent/30"
          : "border-border bg-surface-2 hover:border-slate-500"
      )}
    >
      {selected && <span className="absolute top-2 right-2 w-2 h-2 rounded-full bg-accent" />}
      {children}
    </button>
  );
}

const PIPELINE_STEPS = [
  { icon: Wand2,        label: "Script",  desc: "AI writes narration for each scene" },
  { icon: Image,        label: "Images",  desc: "Visual generated per scene" },
  { icon: Mic,          label: "Audio",   desc: "Text-to-speech narration" },
  { icon: Film,         label: "Video",   desc: "Scenes assembled with transitions" },
];

export default function CreatePage() {
  const router = useRouter();
  const { toast } = useToast();
  const [topic, setTopic] = useState("");
  const [sceneCount, setSceneCount] = useState(3);
  const [scriptStyle, setScriptStyle] = useState("cinematic");
  const [voice, setVoice] = useState("rachel");
  const [visualStyle, setVisualStyle] = useState("cinematic");
  const [showAdvanced, setShowAdvanced] = useState(false);

  const { data: costData } = useQuery({
    queryKey: ["credits-estimate", sceneCount],
    queryFn: () => estimateCredits({ scene_count: sceneCount }),
    staleTime: 60_000,
  });

  const mutation = useMutation({
    mutationFn: () => submitJob({
      topic: topic.trim(),
      scene_count: sceneCount,
      script_style: scriptStyle,
      voice: voice,
      visual_style: visualStyle,
    }),
    onSuccess: (data) => {
      toast("success", "Video job submitted! Tracking progress…");
      router.push(`/jobs/${data.job_id}`);
    },
    onError: (err: Error) => {
      toast("error", err.message || "Failed to submit job.");
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!topic.trim()) return;
    mutation.mutate();
  };

  const charCount = topic.length;
  const isReady = topic.trim().length > 0 && !mutation.isPending;

  return (
    <div className="fade-in">
      {/* Page header */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-100">Create Video</h1>
        <p className="mt-1 text-slate-400 text-sm">
          Describe your topic and let AI generate a full narrated video.
        </p>
      </div>

      {/* Two-column layout on desktop */}
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_360px] gap-6 items-start">

        {/* ── Left: form ─────────────────────────────────────────── */}
        <form onSubmit={handleSubmit} className="space-y-5">

          {/* Topic */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold uppercase tracking-widest text-slate-400">
                Topic
              </label>
              <span className={clsx("text-xs transition", charCount > 180 ? "text-amber-400" : "text-slate-600")}>
                {charCount}/200
              </span>
            </div>
            <div className="relative">
              <textarea
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="e.g. The future of artificial intelligence and how it will transform every industry over the next decade"
                maxLength={200}
                rows={4}
                required
                className="w-full bg-surface-2 border border-border rounded-xl px-4 py-3.5 text-slate-100 placeholder-slate-600 focus:outline-none focus:border-accent focus:ring-1 focus:ring-accent/30 transition resize-none text-sm leading-relaxed"
              />
              {topic && (
                <div className="absolute bottom-3 right-3">
                  <Wand2 className="w-4 h-4 text-accent opacity-60" />
                </div>
              )}
            </div>
          </div>

          {/* Scene count */}
          <div className="bg-surface-2 border border-border rounded-xl p-4 space-y-3">
            <div className="flex items-center justify-between">
              <label className="text-sm font-semibold text-slate-200">
                Number of Scenes
              </label>
              <div className="flex items-center gap-2">
                <span className="text-2xl font-bold text-accent">{sceneCount}</span>
                {costData && (
                  <span className="text-xs text-slate-500 bg-surface px-2 py-0.5 rounded-full border border-border">
                    {costData.total_cost} credits
                  </span>
                )}
              </div>
            </div>
            <input
              type="range"
              min={1}
              max={10}
              value={sceneCount}
              onChange={(e) => setSceneCount(Number(e.target.value))}
              className="w-full"
            />
            <div className="flex justify-between text-xs text-slate-600">
              <span>1 — Quick</span>
              <span>5 — Standard</span>
              <span>10 — Full</span>
            </div>
          </div>

          {/* Advanced settings */}
          <div className="border border-border rounded-xl overflow-hidden">
            <button
              type="button"
              onClick={() => setShowAdvanced(!showAdvanced)}
              className="w-full flex items-center justify-between px-4 py-3.5 text-sm text-slate-300 hover:bg-surface-2 transition"
            >
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-slate-400" />
                <span className="font-medium">Advanced Settings</span>
                <span className="text-xs text-slate-600 bg-surface-2 px-2 py-0.5 rounded-full border border-border">
                  Optional
                </span>
              </div>
              {showAdvanced
                ? <ChevronUp className="w-4 h-4 text-slate-400" />
                : <ChevronDown className="w-4 h-4 text-slate-400" />}
            </button>

            {showAdvanced && (
              <div className="border-t border-border bg-surface-2/50 p-4 space-y-5">
                {/* Script style */}
                <div className="space-y-2">
                  <div className="flex items-center gap-2">
                    <Wand2 className="w-3.5 h-3.5 text-slate-400" />
                    <label className="text-xs font-semibold uppercase tracking-widest text-slate-400">
                      Script Style
                    </label>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    {SCRIPT_STYLES.map((s) => (
                      <OptionCard key={s.value} selected={scriptStyle === s.value} onClick={() => setScriptStyle(s.value)}>
                        <p className="text-sm font-medium text-slate-200">{s.label}</p>
                        <p className="text-xs text-slate-500 mt-0.5">{s.desc}</p>
                      </OptionCard>
                    ))}
                  </div>
                </div>

                {/* Voice */}
                <div className="space-y-2">
                  <div className="flex items-center gap-2">
                    <Mic className="w-3.5 h-3.5 text-slate-400" />
                    <label className="text-xs font-semibold uppercase tracking-widest text-slate-400">
                      Voice
                    </label>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    {VOICE_OPTIONS.map((v) => (
                      <OptionCard key={v.value} selected={voice === v.value} onClick={() => setVoice(v.value)}>
                        <p className="text-sm font-medium text-slate-200">{v.label}</p>
                        <p className="text-xs text-slate-500 mt-0.5">{v.desc}</p>
                      </OptionCard>
                    ))}
                  </div>
                </div>

                {/* Visual style */}
                <div className="space-y-2">
                  <div className="flex items-center gap-2">
                    <Image className="w-3.5 h-3.5 text-slate-400" />
                    <label className="text-xs font-semibold uppercase tracking-widest text-slate-400">
                      Visual Style
                    </label>
                  </div>
                  <div className="grid grid-cols-4 gap-2">
                    {VISUAL_STYLES.map((v) => (
                      <button
                        key={v.value}
                        type="button"
                        onClick={() => setVisualStyle(v.value)}
                        className={clsx(
                          "relative h-16 rounded-xl border transition-all bg-gradient-to-br",
                          v.color,
                          visualStyle === v.value
                            ? "border-accent ring-1 ring-accent/30"
                            : "border-border hover:border-slate-500"
                        )}
                      >
                        <span className="absolute inset-x-0 bottom-1.5 text-center text-xs font-medium text-slate-300">
                          {v.label}
                        </span>
                        {visualStyle === v.value && (
                          <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-accent" />
                        )}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="flex items-start gap-2 bg-surface rounded-lg px-3 py-2.5 border border-border">
                  <Info className="w-3.5 h-3.5 text-slate-500 shrink-0 mt-0.5" />
                  <p className="text-xs text-slate-500 leading-relaxed">
                    Style and voice settings apply when real providers (OpenAI, ElevenLabs) are configured in{" "}
                    <code className="text-slate-400 bg-surface-2 px-1 rounded">.env</code>.
                    Voice selection requires{" "}
                    <code className="text-slate-400 bg-surface-2 px-1 rounded">TTS_PROVIDER=elevenlabs</code>.
                  </p>
                </div>
              </div>
            )}
          </div>

          {/* Cost summary */}
          {costData && (
            <div className="flex items-center justify-between bg-surface-2 border border-border rounded-xl px-4 py-3">
              <div className="flex items-center gap-2">
                <Zap className="w-4 h-4 text-amber-400" />
                <span className="text-sm text-slate-300">Estimated cost</span>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-sm font-bold text-amber-400">{costData.total_cost} credits</span>
                <span className="text-xs text-slate-500">({costData.credits_per_scene} × {sceneCount} scenes)</span>
              </div>
            </div>
          )}

          {/* Error */}
          {mutation.isError && (
            <div className="bg-red-500/10 border border-red-500/30 rounded-xl px-4 py-3 text-sm text-red-400 flex items-center gap-2">
              <span className="w-1.5 h-1.5 rounded-full bg-red-400 shrink-0" />
              {(mutation.error as Error)?.message || "Failed to submit job."}
            </div>
          )}

          {/* Submit */}
          <button
            type="submit"
            disabled={!isReady}
            className={clsx(
              "w-full flex items-center justify-center gap-2.5 font-semibold py-3.5 rounded-xl transition-all text-sm",
              isReady
                ? "bg-accent hover:bg-accent-dim text-white hover:shadow-glow-accent"
                : "bg-surface-2 text-slate-600 cursor-not-allowed border border-border"
            )}
          >
            {mutation.isPending ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Generating your video…
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                Generate Video
                {sceneCount > 0 && (
                  <span className="text-xs opacity-70">
                    · {sceneCount} scene{sceneCount !== 1 ? "s" : ""}
                  </span>
                )}
              </>
            )}
          </button>
        </form>

        {/* ── Right: info panel ──────────────────────────────────── */}
        <div className="space-y-4 lg:sticky lg:top-0">

          {/* Pipeline overview */}
          <div className="bg-surface border border-border rounded-xl overflow-hidden">
            <div className="px-5 py-4 border-b border-border">
              <h2 className="text-sm font-semibold text-slate-200">How it works</h2>
            </div>
            <div className="p-4 space-y-3">
              {PIPELINE_STEPS.map((step, i) => (
                <div key={step.label} className="flex items-start gap-3">
                  <div className="w-7 h-7 rounded-lg bg-accent/10 flex items-center justify-center shrink-0 mt-0.5">
                    <step.icon className="w-3.5 h-3.5 text-accent" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono text-slate-600">{i + 1}.</span>
                      <span className="text-sm font-medium text-slate-200">{step.label}</span>
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5">{step.desc}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Tips */}
          <div className="bg-surface border border-border rounded-xl p-4 space-y-3">
            <h2 className="text-sm font-semibold text-slate-200">Tips for best results</h2>
            <ul className="space-y-2">
              {[
                "Be specific — 'climate change impact on agriculture' beats 'environment'",
                "3–5 scenes is the sweet spot for most topics",
                "Longer topics produce more detailed scripts",
              ].map((tip) => (
                <li key={tip} className="flex items-start gap-2 text-xs text-slate-500">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                  {tip}
                </li>
              ))}
            </ul>
          </div>

          {/* Estimated time */}
          <div className="bg-surface border border-border rounded-xl p-4">
            <div className="flex items-center gap-2 mb-2">
              <Clock className="w-4 h-4 text-slate-400" />
              <h2 className="text-sm font-semibold text-slate-200">Estimated time</h2>
            </div>
            <p className="text-2xl font-bold text-slate-100">
              {sceneCount <= 3 ? "1–2 min" : sceneCount <= 6 ? "2–4 min" : "4–8 min"}
            </p>
            <p className="text-xs text-slate-500 mt-1">
              for {sceneCount} scene{sceneCount !== 1 ? "s" : ""} with default providers
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
