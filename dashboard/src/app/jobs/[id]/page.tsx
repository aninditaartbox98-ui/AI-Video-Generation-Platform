"use client";

import { useParams } from "next/navigation";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { fetchJob, videoUrl, cancelJob } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";
import { PipelineVisualizer } from "@/components/PipelineVisualizer";
import { JobDetailSkeleton } from "@/components/Skeleton";
import { ArrowLeft, Download, AlertCircle, Film, XCircle } from "lucide-react";
import { useToast } from "@/components/Toast";
import Link from "next/link";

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

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const { data: job, isLoading, isError } = useQuery({
    queryKey: ["job", id],
    queryFn: () => fetchJob(id),
    refetchInterval: (query) => {
      const s = query.state.data?.status;
      return s === "pending" || s === "processing" ? 2000 : false;
    },
  });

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
          <div className="flex items-center gap-2">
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
          </div>
        </div>

        <ProgressBar value={job.progress} />

        {job.status === "processing" && (
          <p className="text-sm text-slate-400">{job.step}</p>
        )}

        <div className="grid grid-cols-2 gap-3 text-xs text-slate-500 pt-1">
          <div>
            <span className="text-slate-600">Created</span>
            <p className="text-slate-400 mt-0.5">{formatDate(job.created_at)}</p>
          </div>
          <div>
            <span className="text-slate-600">Updated</span>
            <p className="text-slate-400 mt-0.5">{formatDate(job.updated_at)}</p>
          </div>
        </div>
      </div>

      {/* Pipeline visualizer */}
      <PipelineVisualizer job={job} />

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

      {/* Final video */}
      {job.status === "done" && job.video_filename && (
        <div className="bg-surface border border-border rounded-xl p-5 space-y-4">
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
            className="inline-flex items-center gap-2 bg-accent hover:bg-accent-dim text-white text-sm font-semibold px-4 py-2 rounded-lg transition"
          >
            <Download className="w-4 h-4" />
            Download MP4
          </a>
        </div>
      )}
    </div>
  );
}
