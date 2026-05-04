import clsx from "clsx";

type Status = "pending" | "processing" | "done" | "failed";

const CONFIG: Record<Status, { label: string; dot: string; classes: string }> = {
  pending:    { label: "Pending",    dot: "bg-slate-400",   classes: "text-slate-400 bg-slate-400/10 border-slate-400/20" },
  processing: { label: "Processing", dot: "bg-amber-400 animate-pulse", classes: "text-amber-400 bg-amber-400/10 border-amber-400/20" },
  done:       { label: "Done",       dot: "bg-emerald-400", classes: "text-emerald-400 bg-emerald-400/10 border-emerald-400/20" },
  failed:     { label: "Failed",     dot: "bg-red-400",     classes: "text-red-400 bg-red-400/10 border-red-400/20" },
};

export function StatusBadge({ status }: { status: string }) {
  const cfg = CONFIG[status as Status] ?? CONFIG.pending;
  return (
    <span className={clsx(
      "inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold border",
      cfg.classes
    )}>
      <span className={clsx("w-1.5 h-1.5 rounded-full shrink-0", cfg.dot)} />
      {cfg.label}
    </span>
  );
}
