"use client";

import Link from "next/link";
import { JobStatus } from "@/lib/api";
import { StatusBadge } from "./StatusBadge";

function formatDate(iso: string) {
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function JobRow({ job }: { job: JobStatus }) {
  return (
    <Link
      href={`/jobs/${job.job_id}`}
      className="grid grid-cols-[1fr_2fr_120px_80px_140px] gap-4 px-4 py-3 border-b border-border last:border-0 hover:bg-surface-2 transition-colors items-center"
    >
      {/* Job ID */}
      <span className="font-mono text-xs text-slate-400 truncate">
        {job.job_id}
      </span>

      {/* Topic */}
      <span className="text-sm text-slate-200 truncate">{job.topic}</span>

      {/* Status */}
      <StatusBadge status={job.status} />

      {/* Progress */}
      <div className="flex items-center gap-2">
        <div className="flex-1 h-1.5 bg-surface-3 rounded-full overflow-hidden">
          <div
            className="h-full bg-accent rounded-full transition-all duration-500"
            style={{ width: `${job.progress}%` }}
          />
        </div>
        <span className="text-xs text-slate-500 w-7 text-right shrink-0">
          {job.progress}%
        </span>
      </div>

      {/* Created at */}
      <span className="text-xs text-slate-500">{formatDate(job.created_at)}</span>
    </Link>
  );
}
