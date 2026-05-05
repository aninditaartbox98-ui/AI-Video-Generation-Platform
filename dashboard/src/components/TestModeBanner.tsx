"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, XCircle } from "lucide-react";
import { fetchHealth } from "@/lib/api";

export function TestModeBanner() {
  const { data: health } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    staleTime: 60_000,
    retry: false,
  });

  if (!health) return null;

  // Check service status
  const llmStatus = health.services?.llm?.status === "ok";
  const visualStatus = health.services?.visual?.status === "ok";
  const ttsStatus = health.services?.tts?.status === "ok";

  // Determine if we're in test mode (some services degraded)
  const isTestMode = !visualStatus || !ttsStatus;
  const isFullyOperational = llmStatus && visualStatus && ttsStatus;

  if (isFullyOperational) {
    return (
      <div className="bg-emerald-500/10 border-b border-emerald-500/20 px-4 py-2">
        <div className="max-w-7xl mx-auto flex items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            <p className="text-sm text-emerald-300">
              <span className="font-semibold">All systems operational</span>
              {" · "}
              Full AI generation active
            </p>
          </div>
        </div>
      </div>
    );
  }

  if (!isTestMode) return null;

  return (
    <div className="bg-amber-500/10 border-b border-amber-500/20 px-4 py-3">
      <div className="max-w-7xl mx-auto">
        <div className="flex items-start gap-3">
          <AlertCircle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
          <div className="flex-1 min-w-0">
            <p className="text-sm font-semibold text-amber-300">
              ⚠️ Running in Test Mode
            </p>
            <p className="text-xs text-amber-200/80 mt-1">
              Some services are using fallbacks. Videos will be generated with limited quality.
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-3 text-xs">
              <ServiceStatus
                label="Script (LLM)"
                status={llmStatus}
                detail={health.services?.llm?.detail}
              />
              <ServiceStatus
                label="Images"
                status={visualStatus}
                detail={health.services?.visual?.detail || "Using placeholders"}
              />
              <ServiceStatus
                label="Voice"
                status={ttsStatus}
                detail={health.services?.tts?.detail || "Using local TTS"}
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function ServiceStatus({
  label,
  status,
  detail,
}: {
  label: string;
  status: boolean;
  detail?: string;
}) {
  return (
    <div className="flex items-center gap-1.5">
      {status ? (
        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
      ) : (
        <XCircle className="w-3.5 h-3.5 text-amber-400" />
      )}
      <span className={status ? "text-emerald-300" : "text-amber-300"}>
        {label}
      </span>
      {detail && (
        <span className="text-slate-400">
          ({detail})
        </span>
      )}
    </div>
  );
}
