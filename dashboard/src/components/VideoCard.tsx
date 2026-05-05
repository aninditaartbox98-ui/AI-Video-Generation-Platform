"use client";

import { Download, Eye, Loader2, Play, RefreshCcw, Trash2 } from "lucide-react";
import clsx from "clsx";
import { useState } from "react";
import { StatusBadge } from "./StatusBadge";
import { JobStatus, videoUrl } from "@/lib/api";

function formatDate(iso: string) {
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatDuration(seconds: number | null | undefined): string {
  if (seconds == null) return "—";
  const total = Math.round(seconds);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${s.toString().padStart(2, "0")}`;
}

interface VideoCardProps {
  job: JobStatus;
  isRetrying: boolean;
  isDeleting: boolean;
  onPreview: (jobId: string) => void;
  onRetry: (jobId: string) => void;
  onDelete: (jobId: string) => void;
}

export function VideoCard({ job, isRetrying, isDeleting, onPreview, onRetry, onDelete }: VideoCardProps) {
  const hasDownload = job.status === "done" && job.video_filename;
  const canRetry = job.status === "failed";
  const canDelete = job.status === "pending";
  const durationLabel = formatDuration(job.duration_seconds);
  const hasThumbnail = job.status === "done" && !!job.thumbnail_url;

  // Track whether the thumbnail loaded successfully.
  // On error (401, 404, network), we hide both the img AND the overlay gradient
  // so there's no visual artifact left behind.
  const [thumbFailed, setThumbFailed] = useState(false);
  const showThumbnail = hasThumbnail && !thumbFailed;

  return (
    <div className="group rounded-3xl border border-border bg-surface shadow-sm transition duration-300 hover:-translate-y-0.5 hover:shadow-2xl">
      <button
        type="button"
        onClick={() => onPreview(job.job_id)}
        className={clsx(
          "relative flex h-48 w-full items-center justify-center overflow-hidden rounded-t-3xl text-slate-400 transition-transform duration-300",
          job.status === "failed"
            ? "bg-gradient-to-br from-red-950 via-slate-950 to-slate-900"
            : "bg-gradient-to-br from-slate-900 via-slate-800 to-slate-950 hover:scale-[1.01]"
        )}
      >
        {/* Real thumbnail when available — hidden cleanly on any load error */}
        {showThumbnail && (
          <img
            src={job.thumbnail_url!}
            alt={job.topic}
            className="absolute inset-0 w-full h-full object-cover opacity-60"
            onError={() => setThumbFailed(true)}
          />
        )}

        {/* Overlay gradient — only shown when thumbnail is present and loaded */}
        {showThumbnail && (
          <div className="absolute inset-0 opacity-70 bg-gradient-to-br from-slate-950/70 via-slate-950/30 to-transparent" />
        )}

        {job.status === "done" ? (
          <div className="relative flex flex-col items-center gap-3 text-center">
            <div className="flex h-16 w-16 items-center justify-center rounded-full border border-white/10 bg-white/10 text-white shadow-2xl shadow-slate-950/30 transition duration-300 group-hover:scale-105">
              <Play className="h-7 w-7" />
            </div>
            <p className="text-sm font-semibold text-white">Watch asset</p>
            <p className="text-xs text-slate-300">Final output ready</p>
          </div>
        ) : job.status === "failed" ? (
          <div className="relative flex flex-col items-center gap-3 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-full bg-red-500/20 text-red-300 shadow-inner shadow-red-950/20">
              <span className="text-2xl">!</span>
            </div>
            <p className="text-sm font-semibold text-white">Generation failed</p>
            <p className="text-xs text-slate-300">Retry to create a fresh asset</p>
          </div>
        ) : (
          <div className="relative flex flex-col items-center gap-3 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-full bg-slate-950/80 text-slate-200 shadow-lg shadow-slate-950/30">
              <Loader2 className="h-6 w-6 animate-spin" />
            </div>
            <p className="text-sm font-semibold text-white">Rendering asset</p>
            <p className="text-xs text-slate-300">{job.step}</p>
          </div>
        )}

        <div className="pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-slate-950/90 to-transparent px-4 py-3 text-left">
          <p className="text-xs uppercase tracking-[0.2em] text-slate-500">Video asset</p>
          <p className="text-sm font-semibold text-slate-100 truncate">{job.topic}</p>
        </div>
      </button>

      <div className="space-y-4 p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-sm font-semibold text-slate-100 overflow-hidden text-ellipsis whitespace-nowrap">{job.topic}</p>
            <p className="mt-1 text-xs text-slate-500">{formatDate(job.created_at)}</p>
          </div>
          <StatusBadge status={job.status} />
        </div>

        <div className="grid grid-cols-2 gap-3 rounded-3xl border border-border bg-surface-2 p-3 text-xs text-slate-400">
          <div>
            <p className="text-[11px] uppercase tracking-[0.22em] text-slate-500">Duration</p>
            <p className="mt-1 text-slate-200">{durationLabel}</p>
          </div>
          <div>
            <p className="text-[11px] uppercase tracking-[0.22em] text-slate-500">Step</p>
            <p className="mt-1 text-slate-200 truncate">{job.step}</p>
          </div>
        </div>

        {(job.status === "pending" || job.status === "processing") && (
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>Progress</span>
              <span>{job.progress}%</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-surface-2">
              <div
                className="h-full rounded-full bg-gradient-to-r from-accent to-sky-400 transition-all duration-500"
                style={{ width: `${job.progress}%` }}
              />
            </div>
          </div>
        )}

        <div className="grid gap-3 sm:grid-cols-2">
          <button
            type="button"
            onClick={() => onPreview(job.job_id)}
            className="inline-flex w-full items-center justify-center gap-2 rounded-2xl border border-border bg-surface-2 px-3 py-2 text-sm font-semibold text-slate-100 transition hover:border-accent hover:text-white"
          >
            <Eye className="w-4 h-4" />
            Preview
          </button>

          {hasDownload ? (
            <a
              href={videoUrl(job.video_filename as string)}
              download={job.video_filename as string}
              className="inline-flex w-full items-center justify-center gap-2 rounded-2xl border border-border bg-surface-2 px-3 py-2 text-sm font-semibold text-slate-100 transition hover:border-accent hover:text-white"
            >
              <Download className="w-4 h-4" />
              Download
            </a>
          ) : (
            <button
              type="button"
              disabled
              className="inline-flex w-full items-center justify-center gap-2 rounded-2xl border border-border bg-surface-2 px-3 py-2 text-sm font-semibold text-slate-500 cursor-not-allowed"
            >
              <Download className="w-4 h-4" />
              Download
            </button>
          )}

          <button
            type="button"
            onClick={() => onRetry(job.job_id)}
            disabled={!canRetry || isRetrying}
            className="inline-flex w-full items-center justify-center gap-2 rounded-2xl border border-border bg-surface-2 px-3 py-2 text-sm font-semibold text-slate-100 transition hover:border-accent hover:text-white disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isRetrying ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCcw className="w-4 h-4" />}
            {isRetrying ? "Retrying..." : "Retry"}
          </button>

          <button
            type="button"
            onClick={() => onDelete(job.job_id)}
            disabled={!canDelete || isDeleting}
            className="inline-flex w-full items-center justify-center gap-2 rounded-2xl border border-border bg-surface-2 px-3 py-2 text-sm font-semibold text-slate-100 transition hover:border-red-400 hover:text-red-300 disabled:cursor-not-allowed disabled:opacity-50"
            title={canDelete ? "Delete this pending job" : "Delete supported for pending jobs only"}
          >
            {isDeleting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Trash2 className="w-4 h-4" />}
            {isDeleting ? "Deleting..." : "Delete"}
          </button>
        </div>
      </div>
    </div>
  );
}
