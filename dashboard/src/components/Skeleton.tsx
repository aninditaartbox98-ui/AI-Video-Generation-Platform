import clsx from "clsx";

interface SkeletonProps {
  className?: string;
}

export function Skeleton({ className }: SkeletonProps) {
  return (
    <div
      className={clsx(
        "animate-pulse rounded-lg bg-surface-2",
        className
      )}
    />
  );
}

export function JobRowSkeleton() {
  return (
    <div className="grid grid-cols-[1fr_2fr_120px_80px_140px] gap-4 px-4 py-3 border-b border-border items-center">
      <Skeleton className="h-3 w-20" />
      <Skeleton className="h-3 w-40" />
      <Skeleton className="h-5 w-20 rounded-full" />
      <Skeleton className="h-2 w-full" />
      <Skeleton className="h-3 w-28" />
    </div>
  );
}

export function JobDetailSkeleton() {
  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <Skeleton className="h-4 w-20" />
      <div className="bg-surface border border-border rounded-xl p-5 space-y-4">
        <div className="flex justify-between">
          <div className="space-y-2">
            <Skeleton className="h-6 w-48" />
            <Skeleton className="h-3 w-24" />
          </div>
          <Skeleton className="h-6 w-20 rounded-full" />
        </div>
        <Skeleton className="h-2 w-full" />
        <div className="grid grid-cols-2 gap-3">
          <Skeleton className="h-10" />
          <Skeleton className="h-10" />
        </div>
      </div>
      <div className="bg-surface border border-border rounded-xl p-5 space-y-3">
        <Skeleton className="h-4 w-32" />
        <div className="flex gap-2">
          {[...Array(6)].map((_, i) => (
            <Skeleton key={i} className="h-7 w-20" />
          ))}
        </div>
      </div>
    </div>
  );
}
