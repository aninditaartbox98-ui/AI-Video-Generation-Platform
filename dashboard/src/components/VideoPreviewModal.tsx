"use client";

import { ArrowRight, Download, Loader2, RefreshCcw, Trash2, X } from "lucide-react";
import { useEffect } from "react";
import { StatusBadge } from "./StatusBadge";
import { JobStatus, videoUrl } from "@/lib/api";

interface VideoPreviewModalProps {
  open: boolean;
  job?: JobStatus;
  isRetrying: boolean;
  isDeleting: boolean;
  onClose: () => void;
  onRetry: (jobId: string) => void;
  onDelete: (jobId: string) => void;
}

function formatDate(iso: string) {
  return new Date(iso).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatDuration(seconds: number | null | undefined): string {
  if (seconds == null) return "—";
  const total = Math.round(seconds);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export function VideoPreviewModal({
  open,
  job,
  isRetrying,
  isDeleting,
  onClose,
  onRetry,
  onDelete,
}: VideoPreviewModalProps) {
  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-950/95 p-4 backdrop-blur-md transition-opacity duration-300 ease-out">
      <div className="absolute inset-0 bg-slate-950/80" onClick={onClose} />
      <div className="relative z-10 w-full max-w-6xl overflow-hidden rounded-[2rem] border border-white/10 bg-slate-950 shadow-[0_30px_120px_-30px_rgba(0,0,0,0.80)] transition duration-300 ease-out transform-gpu motion-reduce:transition-none">
        <div className="flex items-center justify-between border-b border-border px-5 py-4">
          <div>
            <p className="text-sm uppercase tracking-[0.24em] text-slate-500">Video preview</p>
            <h2 className="mt-1 text-lg font-semibold text-slate-100">{job?.topic ?? "Loading asset"}</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="inline-flex h-10 w-10 items-center justify-center rounded-3xl border border-border text-slate-300 transition hover:bg-surface-2 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-[1.7fr_0.9fr] gap-6 p-5">
          <div className="space-y-4">
            <div className="rounded-[1.75rem] bg-black p-4 shadow-[inset_0_0_0_1px_rgba(255,255,255,0.03)]">
              {job?.status === "done" && job.video_filename ? (
                <video
                  src={videoUrl(job.video_filename)}
                  controls
                  preload="metadata"
                  className="h-full w-full rounded-[1.5rem] bg-black"
                />
              ) : (
                <div className="flex min-h-[320px] flex-col items-center justify-center gap-4 rounded-[1.5rem] border border-dashed border-slate-700 bg-slate-950/70 p-8 text-center text-slate-300">
                  <ArrowRight className="h-12 w-12 text-slate-500" />
                  <p className="text-xl font-semibold text-slate-100">
                    {job?.status === "failed" ? "Video unavailable" : "Preview will appear here"}
                  </p>
                  <p className="max-w-lg text-sm text-slate-500">
                    {job?.status === "failed"
                      ? "This video failed during generation. Retry to create a fresh version."
                      : job?.status === "processing"
                        ? "The asset is still rendering. Come back once the process completes."
                        : "Select a ready video asset to preview the final output."}
                  </p>
                </div>
              )}
            </div>

            {job?.status === "failed" && job.error ? (
              <div className="rounded-3xl border border-red-500/20 bg-red-500/10 p-4 text-sm text-red-200">
                <p className="font-semibold">Generation failed</p>
                <p className="mt-2 text-slate-200">{job.error}</p>
              </div>
            ) : null}

            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => onRetry(job?.job_id ?? "")}
                disabled={!job || job.status !== "failed" || isRetrying}
                className="inline-flex items-center gap-2 rounded-2xl border border-border bg-slate-900/80 px-4 py-3 text-sm font-semibold text-slate-100 transition hover:border-accent hover:text-white disabled:cursor-not-allowed disabled:opacity-50"
              >
                {isRetrying ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCcw className="w-4 h-4" />}
                {isRetrying ? "Retrying..." : "Retry"}
              </button>
              <button
                type="button"
                onClick={() => onDelete(job?.job_id ?? "")}
                disabled={!job || job.status !== "pending" || isDeleting}
                className="inline-flex items-center gap-2 rounded-2xl border border-border bg-slate-900/80 px-4 py-3 text-sm font-semibold text-slate-100 transition hover:border-red-400 hover:text-red-300 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {isDeleting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Trash2 className="w-4 h-4" />}
                {isDeleting ? "Deleting..." : "Delete"}
              </button>
              <a
                href={job?.status === "done" && job.video_filename ? videoUrl(job.video_filename) : undefined}
                download={job?.video_filename ?? undefined}
                className={`inline-flex items-center gap-2 rounded-2xl border border-border px-4 py-3 text-sm font-semibold transition ${job?.status === "done" && job.video_filename ? "bg-accent text-white hover:bg-accent-dim" : "cursor-not-allowed bg-surface-2 text-slate-500"}`}
              >
                <Download className="w-4 h-4" />
                Download
              </a>
            </div>
          </div>

          <div className="space-y-4 rounded-3xl border border-border bg-surface-2 p-5">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="text-xs uppercase tracking-[0.24em] text-slate-500">Asset metadata</p>
                <p className="mt-1 text-sm font-semibold text-slate-100">Video output details</p>
              </div>
              <StatusBadge status={job?.status ?? "pending"} />
            </div>

            <div className="space-y-3 text-sm text-slate-400">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <p className="text-xs uppercase tracking-[0.24em] text-slate-500">Created</p>
                  <p className="mt-1 text-slate-200">{job ? formatDate(job.created_at) : "—"}</p>
                </div>
                <div>
                  <p className="text-xs uppercase tracking-[0.24em] text-slate-500">Updated</p>
                  <p className="mt-1 text-slate-200">{job ? formatDate(job.updated_at) : "—"}</p>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <p className="text-xs uppercase tracking-[0.24em] text-slate-500">Duration</p>
                  <p className="mt-1 text-slate-200">{formatDuration(job?.duration_seconds)}</p>
                </div>
                <div>
                  <p className="text-xs uppercase tracking-[0.24em] text-slate-500">Current step</p>
                  <p className="mt-1 text-slate-200">{job?.step ?? "—"}</p>
                </div>
              </div>

              <div className="space-y-2 rounded-3xl border border-border bg-slate-950/60 p-4">
                <p className="text-xs uppercase tracking-[0.24em] text-slate-500">Asset projection</p>
                <p className="text-sm text-slate-200">
                  This page is your library view of generated video outputs. Future versions may support collections, versions, and rename/duplicate actions.
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
