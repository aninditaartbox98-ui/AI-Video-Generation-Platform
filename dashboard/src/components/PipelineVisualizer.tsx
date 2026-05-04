"use client";

import { JobStatus } from "@/lib/api";
import { CheckCircle2, Circle, Loader2, XCircle, ArrowRight } from "lucide-react";
import clsx from "clsx";

// Pipeline stages derived from the step label coming from the backend
const STAGES = [
  { key: "script",  label: "Script",  match: /script/i },
  { key: "image",   label: "Image",   match: /image/i },
  { key: "audio",   label: "Audio",   match: /audio/i },
  { key: "clip",    label: "Clip",    match: /clip/i },
  { key: "assemble",label: "Assemble",match: /assembl/i },
  { key: "done",    label: "Done",    match: /complete/i },
];

function stageStatus(
  stageIndex: number,
  currentStep: string,
  jobStatus: string
): "done" | "active" | "pending" | "failed" {
  if (jobStatus === "failed") {
    // Find which stage was active when it failed
    const activeIdx = STAGES.findIndex((s) => s.match.test(currentStep));
    if (stageIndex < activeIdx) return "done";
    if (stageIndex === activeIdx) return "failed";
    return "pending";
  }

  if (jobStatus === "done") return "done";

  const activeIdx = STAGES.findIndex((s) => s.match.test(currentStep));
  if (activeIdx === -1) {
    // pending / starting
    return stageIndex === 0 ? "active" : "pending";
  }
  if (stageIndex < activeIdx) return "done";
  if (stageIndex === activeIdx) return "active";
  return "pending";
}

export function PipelineVisualizer({ job }: { job: JobStatus }) {
  return (
    <div className="bg-surface border border-border rounded-xl p-5">
      <h3 className="text-sm font-semibold text-slate-300 mb-4">
        Pipeline Progress
      </h3>

      <div className="flex items-center gap-1 flex-wrap">
        {STAGES.map((stage, i) => {
          const s = stageStatus(i, job.step, job.status);
          return (
            <div key={stage.key} className="flex items-center gap-1">
              <div
                className={clsx(
                  "flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-all",
                  s === "done"    && "bg-emerald-500/10 border-emerald-500/30 text-emerald-400",
                  s === "active"  && "bg-accent/10 border-accent/30 text-accent",
                  s === "failed"  && "bg-red-500/10 border-red-500/30 text-red-400",
                  s === "pending" && "bg-surface-2 border-border text-slate-500"
                )}
              >
                {s === "done"    && <CheckCircle2 className="w-3.5 h-3.5" />}
                {s === "active"  && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                {s === "failed"  && <XCircle className="w-3.5 h-3.5" />}
                {s === "pending" && <Circle className="w-3.5 h-3.5" />}
                {stage.label}
              </div>
              {i < STAGES.length - 1 && (
                <ArrowRight className="w-3 h-3 text-slate-600 shrink-0" />
              )}
            </div>
          );
        })}
      </div>

      {/* Current step label */}
      {job.status === "processing" && (
        <p className="mt-3 text-xs text-slate-500">
          Current step:{" "}
          <span className="text-slate-300">{job.step}</span>
        </p>
      )}
    </div>
  );
}
