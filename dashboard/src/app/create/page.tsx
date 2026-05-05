"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Loader2, Sparkles, Download, Wand2, Film,
  Image as ImageIcon, Zap, CheckCircle2, Clock,
} from "lucide-react";
import { submitJob, estimateCredits, fetchJob, videoUrl } from "@/lib/api";
import { useToast } from "@/components/Toast";
import clsx from "clsx";

const STYLES = [
  { value: "cinematic",    label: "Cinematic",    icon: "🎬" },
  { value: "storytelling", label: "Storytelling", icon: "📖" },
  { value: "educational",  label: "Educational",  icon: "🎓" },
  { value: "motivational", label: "Motivational", icon: "⚡" },
];

const FORMATS = [
  { value: "shorts",  label: "Shorts",  ratio: "9:16", icon: "📱" },
  { value: "youtube", label: "YouTube", ratio: "16:9", icon: "🖥️" },
  { value: "square",  label: "Square",  ratio: "1:1",  icon: "⬜" },
];

const QUALITIES = [
  { value: "720p",  label: "720p"  },
  { value: "1080p", label: "1080p" },
  { value: "2k",    label: "2K"    },
  { value: "4k",    label: "4K"    },
];

const TIPS = [
  "Be specific — 'climate change impact on agriculture' beats 'environment'",
  "3–5 scenes is the sweet spot for most topics",
  "Cinematic style works best for storytelling content",
];

export default function CreatePage() {
  const { toast } = useToast();

  const [prompt, setPrompt]   = useState("");
  const [style, setStyle]     = useState("cinematic");
  const [format, setFormat]   = useState("shorts");
  const [quality, setQuality] = useState("1080p");
  const [scenes, setScenes]   = useState(3);
  const [jobId, setJobId]     = useState<string | null>(null);

  const { data: job } = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => fetchJob(jobId as string),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const s = query.state.data?.status;
      return s === "pending" || s === "processing" ? 2000 : false;
    },
  });

  const { data: costData } = useQuery({
    queryKey: ["credits-estimate", scenes],
    queryFn: () => estimateCredits({ scene_count: scenes }),
    staleTime: 60_000,
    retry: false,
  });

  const mutation = useMutation({
    mutationFn: () => submitJob({
      topic: prompt.trim(),
      scene_count: scenes,
      script_style: style,
      aspect_ratio: format,
      quality,
      export_format: "mp4",
    }),
    onSuccess: (data) => {
      setJobId(data.job_id);
      toast("success", "Generating your video…");
    },
    onError: (err: Error) => {
      toast("error", err.message || "Failed to start generation");
    },
  });

  const isGenerating = mutation.isPending || job?.status === "pending" || job?.status === "processing";
  const isDone       = job?.status === "done";
  const isFailed     = job?.status === "failed";

  return (
    <div className="space-y-6 fade-in">

      {/* Page header — matches all other pages */}
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Create Video</h1>
          <p className="mt-1 text-slate-400 text-sm">
            Describe your topic and let AI generate a full narrated video.
          </p>
        </div>
        {costData && (
          <div className="flex items-center gap-2 px-4 py-2 bg-amber-500/10 border border-amber-500/20 rounded-xl">
            <Zap className="w-4 h-4 text-amber-400" />
            <span className="text-sm font-semibold text-amber-400">{costData.total_cost}</span>
            <span className="text-xs text-slate-500">credits</span>
          </div>
        )}
      </div>

      {/* Main workspace — input left, preview right */}
      <div className="flex gap-6 items-start">

        {/* ── LEFT: Input panel ─────────────────────────────── */}
        <div className="w-[400px] shrink-0 space-y-4">

          {/* Prompt */}
          <div className="bg-surface border border-border rounded-xl p-5 space-y-3">
            <label className="input-label">Your Idea</label>
            <textarea
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="e.g. The future of AI and how it will transform every industry"
              rows={5}
              maxLength={200}
              className="input-field resize-none"
            />
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-500">Be specific for best results</span>
              <span className={clsx("font-medium", prompt.length > 180 ? "text-amber-400" : "text-slate-600")}>
                {prompt.length}/200
              </span>
            </div>
          </div>

          {/* Style + Format */}
          <div className="bg-surface border border-border rounded-xl p-5 space-y-4">
            <div className="space-y-2">
              <label className="input-label">Style</label>
              <div className="grid grid-cols-2 gap-2">
                {STYLES.map((s) => (
                  <button
                    key={s.value}
                    type="button"
                    onClick={() => setStyle(s.value)}
                    className={clsx(
                      "flex items-center gap-2 px-3 py-2 rounded-lg border text-sm font-medium transition-all text-left",
                      style === s.value
                        ? "border-accent bg-accent/10 text-slate-100"
                        : "border-border bg-surface-2 text-slate-400 hover:border-slate-500 hover:text-slate-300"
                    )}
                  >
                    <span>{s.icon}</span>
                    <span>{s.label}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-2">
              <label className="input-label">Format</label>
              <div className="grid grid-cols-3 gap-2">
                {FORMATS.map((f) => (
                  <button
                    key={f.value}
                    type="button"
                    onClick={() => setFormat(f.value)}
                    className={clsx(
                      "flex flex-col items-center gap-1 px-2 py-2 rounded-lg border text-xs font-medium transition-all",
                      format === f.value
                        ? "border-accent bg-accent/10 text-slate-100"
                        : "border-border bg-surface-2 text-slate-400 hover:border-slate-500 hover:text-slate-300"
                    )}
                  >
                    <span className="text-base">{f.icon}</span>
                    <span>{f.label}</span>
                    <span className="text-slate-600">{f.ratio}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Scenes + Quality */}
          <div className="bg-surface border border-border rounded-xl p-5 space-y-4">
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="input-label mb-0">Scenes</label>
                <span className="text-sm font-bold text-accent">{scenes}</span>
              </div>
              <input
                type="range"
                min={1} max={10}
                value={scenes}
                onChange={(e) => setScenes(Number(e.target.value))}
                className="w-full"
              />
              <div className="flex justify-between text-xs text-slate-600">
                <span>1 — Quick</span>
                <span>10 — Full</span>
              </div>
            </div>

            <div className="space-y-2">
              <label className="input-label">Quality</label>
              <div className="grid grid-cols-4 gap-2">
                {QUALITIES.map((q) => (
                  <button
                    key={q.value}
                    type="button"
                    onClick={() => setQuality(q.value)}
                    className={clsx(
                      "py-1.5 rounded-lg border text-xs font-medium transition-all",
                      quality === q.value
                        ? "border-accent bg-accent/10 text-slate-100"
                        : "border-border bg-surface-2 text-slate-400 hover:border-slate-500"
                    )}
                  >
                    {q.label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Generate button */}
          <button
            onClick={() => {
              if (!prompt.trim()) { toast("error", "Please enter a topic"); return; }
              mutation.mutate();
            }}
            disabled={!prompt.trim() || isGenerating}
            className={clsx(
              "w-full flex items-center justify-center gap-2 py-3.5 rounded-xl font-semibold text-sm transition-all",
              prompt.trim() && !isGenerating
                ? "bg-accent hover:bg-accent-dim text-white shadow-lg shadow-accent/20 hover:shadow-glow-accent"
                : "bg-surface-2 text-slate-600 cursor-not-allowed border border-border"
            )}
          >
            {isGenerating ? (
              <><Loader2 className="w-4 h-4 animate-spin" /> Generating…</>
            ) : (
              <><Sparkles className="w-4 h-4" /> Generate Video</>
            )}
          </button>

          {/* Tips */}
          <div className="bg-surface border border-border rounded-xl p-5 space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-widest text-slate-500">Tips</h3>
            <ul className="space-y-2">
              {TIPS.map((tip) => (
                <li key={tip} className="flex items-start gap-2 text-xs text-slate-500">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                  {tip}
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* ── RIGHT: Preview canvas (dominant) ──────────────── */}
        <div className="flex-1 min-h-[600px]">

          {!jobId ? (
            /* Empty state */
            <div className="h-full min-h-[600px] bg-surface border border-border rounded-xl flex flex-col items-center justify-center p-12 group hover:border-accent/30 transition-all">
              <div className="w-20 h-20 mb-6 rounded-2xl bg-gradient-to-br from-accent/20 to-sky-500/20 border border-accent/30 flex items-center justify-center group-hover:scale-110 transition-transform duration-500">
                <Film className="w-10 h-10 text-accent" />
              </div>
              <h2 className="text-xl font-bold text-slate-200 mb-2">Your Creative Canvas</h2>
              <p className="text-sm text-slate-400 text-center max-w-sm leading-relaxed mb-8">
                Enter your idea on the left and click Generate. Your video preview will appear here.
              </p>
              <div className="flex items-center gap-3 flex-wrap justify-center">
                {[
                  { icon: Wand2,      label: "AI Script",  color: "text-accent"    },
                  { icon: ImageIcon,  label: "HD Visuals", color: "text-sky-400"   },
                  { icon: Film,       label: "Cinematic",  color: "text-amber-400" },
                ].map(({ icon: Icon, label, color }) => (
                  <div key={label} className="flex items-center gap-2 px-3 py-1.5 bg-surface-2 border border-border rounded-full text-xs">
                    <Icon className={clsx("w-3.5 h-3.5", color)} />
                    <span className="text-slate-400">{label}</span>
                  </div>
                ))}
              </div>
              {/* Estimated time hint */}
              <div className="mt-8 flex items-center gap-2 text-xs text-slate-600">
                <Clock className="w-3.5 h-3.5" />
                <span>
                  {scenes <= 3 ? "~1–2 min" : scenes <= 6 ? "~2–4 min" : "~4–8 min"} for {scenes} scene{scenes !== 1 ? "s" : ""}
                </span>
              </div>
            </div>

          ) : isGenerating ? (
            /* ── PIPELINE FLOW VISUALIZATION ── */
            <div className="h-full min-h-[600px] bg-surface border border-accent/20 rounded-xl flex flex-col p-8 relative overflow-hidden">
              {/* Ambient background */}
              <div className="absolute inset-0 bg-gradient-to-br from-accent/5 via-transparent to-sky-500/5 pointer-events-none" />

              <div className="relative z-10 flex flex-col h-full">

                {/* Header */}
                <div className="flex items-center gap-3 mb-6">
                  <div className="relative">
                    <div className="absolute inset-0 bg-accent/30 rounded-full blur-lg animate-pulse" />
                    <div className="relative w-8 h-8 border-3 border-surface-2 border-t-accent rounded-full animate-spin" style={{ borderWidth: 3 }} />
                  </div>
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-widest text-accent">
                      AI Automation Pipeline
                    </p>
                    <p className="text-sm text-slate-400 mt-0.5">
                      {job?.step || "Initializing…"}
                    </p>
                  </div>
                  <div className="ml-auto text-right">
                    <span className="text-2xl font-bold text-accent">{job?.progress || 0}%</span>
                  </div>
                </div>

                {/* Progress bar */}
                <div className="h-1 bg-surface-2 rounded-full overflow-hidden mb-8">
                  <div
                    className="h-full bg-gradient-to-r from-accent via-sky-400 to-accent rounded-full transition-all duration-700"
                    style={{ width: `${job?.progress || 0}%` }}
                  />
                </div>

                {/* Pipeline stages */}
                <div className="flex-1 space-y-2">
                  {(() => {
                    const progress = job?.progress || 0;

                    // Parse per-scene info from step string
                    // Backend sends: "Stage 2/5 · Image 2/3 — scene name"
                    const stepStr = job?.step || "";
                    const sceneMatch = stepStr.match(/(\d+)\/(\d+)/g);
                    const currentScene = sceneMatch?.[1] ? parseInt(sceneMatch[1].split("/")[0]) : null;
                    const totalScenes = sceneMatch?.[1] ? parseInt(sceneMatch[1].split("/")[1]) : scenes;

                    const STAGES = [
                      {
                        id: "script",
                        label: "Script Generation",
                        sublabel: "LLM → structured scenes",
                        icon: Wand2,
                        color: "accent",
                        activeRange: [0, 10] as [number, number],
                      },
                      {
                        id: "images",
                        label: "Image Generation",
                        sublabel: currentScene && progress >= 10 && progress < 50
                          ? `Scene ${currentScene}/${totalScenes} — visual_prompt → SD`
                          : `${totalScenes} scenes — visual_prompt → SD`,
                        icon: ImageIcon,
                        color: "sky",
                        activeRange: [10, 50] as [number, number],
                      },
                      {
                        id: "audio",
                        label: "Audio Generation",
                        sublabel: currentScene && progress >= 50 && progress < 80
                          ? `Scene ${currentScene}/${totalScenes} — text → TTS`
                          : `${totalScenes} scenes — text → TTS`,
                        icon: Film,
                        color: "violet",
                        activeRange: [50, 80] as [number, number],
                      },
                      {
                        id: "clips",
                        label: "Clip Composition",
                        sublabel: "image + audio → MP4 per scene",
                        icon: Sparkles,
                        color: "amber",
                        activeRange: [80, 90] as [number, number],
                      },
                      {
                        id: "assembly",
                        label: "Final Assembly",
                        sublabel: "clips → final video with transitions",
                        icon: CheckCircle2,
                        color: "emerald",
                        activeRange: [90, 100] as [number, number],
                      },
                    ];

                    return STAGES.map((stage, idx) => {
                      const [start, end] = stage.activeRange;
                      const isActive  = progress >= start && progress < end;
                      const isDone    = progress >= end;
                      const isPending = progress < start;

                      // Per-scene progress within active stage
                      const stageProgress = isActive
                        ? Math.round(((progress - start) / (end - start)) * 100)
                        : isDone ? 100 : 0;

                      const colorMap: Record<string, string> = {
                        accent:  "text-accent border-accent/40 bg-accent/10",
                        sky:     "text-sky-400 border-sky-400/40 bg-sky-400/10",
                        violet:  "text-violet-400 border-violet-400/40 bg-violet-400/10",
                        amber:   "text-amber-400 border-amber-400/40 bg-amber-400/10",
                        emerald: "text-emerald-400 border-emerald-400/40 bg-emerald-400/10",
                      };
                      const iconColor = colorMap[stage.color] || colorMap.accent;

                      // Explicit spinner color map — dynamic Tailwind classes are purged in production
                      const spinnerColorMap: Record<string, string> = {
                        accent:  "text-accent",
                        sky:     "text-sky-400",
                        violet:  "text-violet-400",
                        amber:   "text-amber-400",
                        emerald: "text-emerald-400",
                      };
                      const spinnerColor = spinnerColorMap[stage.color] || "text-accent";

                      return (
                        <div
                          key={stage.id}
                          className={clsx(
                            "flex items-center gap-3 px-4 py-3 rounded-lg border transition-all duration-500",
                            isDone   && "bg-emerald-500/8 border-emerald-500/20",
                            isActive && "bg-accent/8 border-accent/25 shadow-sm",
                            isPending && "opacity-35 border-border bg-transparent",
                          )}
                        >
                          {/* Stage icon */}
                          <div className={clsx(
                            "w-8 h-8 rounded-lg flex items-center justify-center shrink-0 border",
                            isDone   && "bg-emerald-500/15 border-emerald-500/30",
                            isActive && iconColor,
                            isPending && "bg-surface-2 border-border",
                          )}>
                            {isDone ? (
                              <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                            ) : isActive ? (
                              <Loader2 className={clsx("w-4 h-4 animate-spin", spinnerColor)} />
                            ) : (
                              <stage.icon className="w-4 h-4 text-slate-600" />
                            )}
                          </div>

                          {/* Stage info */}
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center gap-2">
                              <span className={clsx(
                                "text-sm font-semibold",
                                isDone   && "text-emerald-400",
                                isActive && "text-slate-100",
                                isPending && "text-slate-600",
                              )}>
                                {stage.label}
                              </span>
                              {isActive && (
                                <span className="text-xs text-accent font-medium px-1.5 py-0.5 bg-accent/15 rounded-full">
                                  Active
                                </span>
                              )}
                              {isDone && (
                                <span className="text-xs text-emerald-400 font-medium">
                                  ✓ Done
                                </span>
                              )}
                            </div>
                            <p className={clsx(
                              "text-xs mt-0.5 truncate",
                              isDone   && "text-emerald-400/60",
                              isActive && "text-slate-400",
                              isPending && "text-slate-700",
                            )}>
                              {stage.sublabel}
                            </p>

                            {/* Per-scene mini progress bar (only when active) */}
                            {isActive && (
                              <div className="mt-2 h-1 bg-surface-2 rounded-full overflow-hidden">
                                <div
                                  className="h-full bg-gradient-to-r from-accent to-sky-400 rounded-full transition-all duration-500"
                                  style={{ width: `${stageProgress}%` }}
                                />
                              </div>
                            )}
                          </div>

                          {/* Stage number */}
                          <span className={clsx(
                            "text-xs font-mono shrink-0",
                            isDone   && "text-emerald-400/50",
                            isActive && "text-accent/70",
                            isPending && "text-slate-700",
                          )}>
                            {idx + 1}/5
                          </span>
                        </div>
                      );
                    });
                  })()}
                </div>

                {/* Footer */}
                <div className="mt-6 pt-4 border-t border-border/50 flex items-center justify-between text-xs text-slate-600">
                  <span>Processing {scenes} scene{scenes !== 1 ? "s" : ""}</span>
                  <span>{scenes <= 3 ? "~1–2 min" : scenes <= 6 ? "~2–4 min" : "~4–8 min"} estimated</span>
                </div>
              </div>
            </div>

          ) : isDone && job?.video_filename ? (
            /* Success state */
            <div className="space-y-4">
              {/* Video player */}
              <div className="relative group">
                <div className="absolute -inset-px bg-gradient-to-r from-accent/30 via-sky-500/20 to-accent/30 rounded-xl blur-sm opacity-60 group-hover:opacity-100 transition-opacity" />
                <div className="relative aspect-video bg-black rounded-xl overflow-hidden border border-border">
                  <video
                    src={videoUrl(job.video_filename)}
                    controls
                    playsInline
                    preload="metadata"
                    className="w-full h-full"
                  />
                </div>
              </div>

              {/* Actions */}
              <div className="flex items-center gap-3">
                <a
                  href={videoUrl(job.video_filename)}
                  download={job.video_filename}
                  className="flex items-center gap-2 px-5 py-2.5 bg-accent hover:bg-accent-dim text-white font-semibold rounded-xl transition-all shadow-lg shadow-accent/20 hover:shadow-glow-accent text-sm"
                >
                  <Download className="w-4 h-4" />
                  Download Video
                </a>
                <button
                  onClick={() => { setJobId(null); setPrompt(""); }}
                  className="flex items-center gap-2 px-5 py-2.5 bg-surface hover:bg-surface-2 border border-border hover:border-accent/50 text-slate-200 font-semibold rounded-xl transition-all text-sm"
                >
                  <Sparkles className="w-4 h-4" />
                  Create Another
                </button>
              </div>

              {/* Video metadata */}
              <div className="flex items-center gap-4 px-4 py-3 bg-surface border border-border rounded-xl text-xs text-slate-400">
                <span className="flex items-center gap-1.5"><Film className="w-3.5 h-3.5 text-accent" />{scenes} scenes</span>
                <span className="w-px h-3 bg-border" />
                <span className="flex items-center gap-1.5"><ImageIcon className="w-3.5 h-3.5 text-sky-400" />{format}</span>
                <span className="w-px h-3 bg-border" />
                <span className="flex items-center gap-1.5"><Sparkles className="w-3.5 h-3.5 text-amber-400" />{quality}</span>
              </div>
            </div>

          ) : isFailed ? (
            /* Error state */
            <div className="h-full min-h-[600px] bg-surface border border-red-500/30 rounded-xl flex flex-col items-center justify-center p-12">
              <div className="w-20 h-20 mb-6 rounded-2xl bg-red-500/10 border border-red-500/30 flex items-center justify-center">
                <Film className="w-10 h-10 text-red-400" />
              </div>
              <h2 className="text-xl font-bold text-slate-200 mb-2">Generation Failed</h2>
              <p className="text-sm text-slate-400 mb-6 text-center max-w-sm">
                {job?.error || "Something went wrong. Please try again with a different prompt."}
              </p>
              <button
                onClick={() => setJobId(null)}
                className="px-5 py-2.5 bg-accent hover:bg-accent-dim text-white font-semibold rounded-xl transition-all shadow-lg shadow-accent/20 text-sm"
              >
                Try Again
              </button>
            </div>

          ) : null}
        </div>
      </div>
    </div>
  );
}
