"use client";

import { useParams, useRouter } from "next/navigation";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { fetchJob, videoUrl, cancelJob, retryJob } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";
import { PipelineVisualizer } from "@/components/PipelineVisualizer";
import { JobDetailSkeleton } from "@/components/Skeleton";
import {
  ArrowLeft, AlertCircle, Film, XCircle, CheckCircle2,
  RefreshCw, Loader2, Zap, Clock,
} from "lucide-react";
import { useToast } from "@/components/Toast";
import Link from "next/link";
import { useState, useEffect } from "react";
import clsx from "clsx";

function ProgressBar({ value }: { value: number }) {
  return (
    <div className="flex items-center gap-3">
      <div className="flex-1 h-2 bg-surface-2 rounded-full overflow-hidden">
        <div
          className="h-full bg-gradient-to-r from-accent to-sky-400 rounded-full transition-all duration-500"
          style={{ width: `${value}%` }}
        />
      </div>
      <span className="text-sm font-bold text-slate-300 w-10 text-right">
        {value}%
      </span>
    </div>
  );
}

function formatDate(iso: string) {
  return new Date(iso).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatTime(iso: string) {
  return new Date(iso).toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function formatDuration(seconds: number | null | undefined): string {
  if (seconds == null) return "—";
  const total = Math.round(seconds);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [stepLog, setStepLog] = useState<{ step: string; time: string }[]>([]);

  const { data: job, isLoading, isError } = useQuery({
    queryKey: ["job", id],
    queryFn: () => fetchJob(id),
    refetchInterval: (query) => {
      const s = query.state.data?.status;
      return s === "pending" || s === "processing" ? 2000 : false;
    },
  });

  // Accumulate pipeline steps as they arrive via polling
  useEffect(() => {
    if (job?.step) {
      setStepLog((prev) => {
        const alreadyLogged = prev.some((entry) => entry.step === job.step);
        if (alreadyLogged) return prev;
        return [...prev, { step: job.step, time: job.updated_at }];
      });
    }
  }, [job?.step, job?.updated_at]);

  const cancelMutation = useMutation({
    mutationFn: () => cancelJob(id),
    onSuccess: () => {
      toast("success", "Job cancelled.");
      queryClient.invalidateQueries({ queryKey: ["job", id] });
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (err: Error) => {
      toast("error", err.message || "Failed to cancel job.");
    },
  });

  const retryMutation = useMutation({
    mutationFn: () => retryJob(id),
    onSuccess: (newJob) => {
      toast("success", "Job resubmitted.");
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      // Client-side navigation — no full page reload
      router.push(`/jobs/${newJob.job_id}`);
    },
    onError: (err: Error) => {
      toast("error", err.message || "Failed to retry job.");
    },
  });

  if (isLoading) {
    return <JobDetailSkeleton />;
  }

  if (isError || !job) {
    return (
      <div className="max-w-3xl space-y-6">
        <div className="bg-red-500/10 border border-red-500/30 rounded-xl px-5 py-4 text-red-400 flex items-center gap-3">
          <AlertCircle className="w-5 h-5 shrink-0" />
          Job not found or backend unreachable.
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-3xl space-y-6">
      {/* Back */}
      <Link
        href="/jobs"
        className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-slate-200 transition"
      >
        <ArrowLeft className="w-4 h-4" />
        All Jobs
      </Link>

      {/* Header */}
      <div className="bg-surface border border-border rounded-xl p-5 space-y-4">
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div>
            <h1 className="text-xl font-bold text-slate-100 capitalize">{job.topic}</h1>
            <p className="mt-0.5 text-xs font-mono text-slate-500">{job.job_id}</p>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <StatusBadge status={job.status} />
            {job.status === "pending" && (
              <button
                onClick={() => cancelMutation.mutate()}
                disabled={cancelMutation.isPending}
                className="flex items-center gap-1.5 text-xs font-medium text-red-400 hover:text-red-300 bg-red-500/10 hover:bg-red-500/20 border border-red-500/20 px-2.5 py-1 rounded-full transition disabled:opacity-50"
              >
                <XCircle className="w-3.5 h-3.5" />
                Cancel
              </button>
            )}
            {job.status === "failed" && (
              <button
                onClick={() => retryMutation.mutate()}
                disabled={retryMutation.isPending}
                className="flex items-center gap-1.5 text-xs font-medium text-accent hover:text-accent-light bg-accent/10 hover:bg-accent/20 border border-accent/20 px-2.5 py-1 rounded-full transition disabled:opacity-50"
              >
                {retryMutation.isPending ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <RefreshCw className="w-3.5 h-3.5" />
                )}
                {retryMutation.isPending ? "Retrying…" : "Retry"}
              </button>
            )}
          </div>
        </div>

        <ProgressBar value={job.progress} />

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs text-slate-500 pt-1">
          <div>
            <span className="text-slate-600">Created</span>
            <p className="text-slate-400 mt-0.5">{formatDate(job.created_at)}</p>
          </div>
          <div>
            <span className="text-slate-600">Updated</span>
            <p className="text-slate-400 mt-0.5">{formatDate(job.updated_at)}</p>
          </div>
          <div>
            <div className="flex items-center gap-1 text-slate-600">
              <Zap className="w-3 h-3" />
              <span>Credits used</span>
            </div>
            <p className={clsx("mt-0.5 font-mono", job.credits_used ? "text-amber-400" : "text-slate-500")}>
              {job.credits_used ?? 0}
            </p>
          </div>
          <div>
            <div className="flex items-center gap-1 text-slate-600">
              <Clock className="w-3 h-3" />
              <span>Duration</span>
            </div>
            <p className="text-slate-400 mt-0.5 font-mono">
              {formatDuration(job.duration_seconds)}
            </p>
          </div>
        </div>
      </div>

      {/* Pipeline visualizer */}
      <PipelineVisualizer job={job} />

      {/* Pipeline step log */}
      {stepLog.length > 0 && (
        <div className="bg-surface border border-border rounded-xl overflow-hidden">
          <div className="px-5 py-4 border-b border-border">
            <h3 className="text-sm font-semibold text-slate-200">Pipeline Log</h3>
          </div>
          <div className="px-5 py-3 space-y-2">
            {stepLog.map((entry, i) => (
              <div key={i} className="flex items-start gap-3">
                <span className="text-xs font-mono text-slate-600 shrink-0 mt-0.5 w-20">
                  {formatTime(entry.time)}
                </span>
                <div className="flex items-center gap-2 flex-1">
                  <span className={
                    i === stepLog.length - 1 && (job.status === "processing" || job.status === "pending")
                      ? "w-1.5 h-1.5 rounded-full bg-accent animate-pulse shrink-0"
                      : "w-1.5 h-1.5 rounded-full bg-emerald-400 shrink-0"
                  } />
                  <p className="text-sm text-slate-300">{entry.step}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Error */}
      {job.status === "failed" && job.error && (
        <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-5">
          <div className="flex items-center gap-2 mb-2">
            <AlertCircle className="w-4 h-4 text-red-400" />
            <h3 className="text-sm font-semibold text-red-400">Error</h3>
          </div>
          <p className="text-sm text-red-300 font-mono break-words">{job.error}</p>
        </div>
      )}

      {/* Final video — prominent when done */}
      {job.status === "done" && job.video_filename && (
        <div className="bg-surface border border-border ring-2 ring-accent/30 rounded-xl p-5 space-y-4">
          {/* Ready badge */}
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-5 h-5 text-emerald-400" />
            <span className="text-sm font-semibold text-emerald-400 bg-emerald-400/10 border border-emerald-400/20 px-3 py-1 rounded-full">
              ✓ Ready to download
            </span>
          </div>

          <div className="flex items-center gap-2">
            <Film className="w-4 h-4 text-accent" />
            <h3 className="text-sm font-semibold text-slate-200">Final Video</h3>
          </div>
          <div className="rounded-lg overflow-hidden bg-black aspect-video">
            <video
              src={videoUrl(job.video_filename)}
              controls
              playsInline
              preload="metadata"
              className="w-full h-full"
            />
          </div>
          <a
            href={videoUrl(job.video_filename)}
            download={job.video_filename}
            className="flex items-center justify-center gap-2 w-full bg-accent hover:bg-accent-dim text-white text-sm font-semibold px-4 py-3 rounded-lg transition"
          >
            <CheckCircle2 className="w-4 h-4" />
            Download MP4
          </a>
        </div>
      )}
    </div>
  );
}
