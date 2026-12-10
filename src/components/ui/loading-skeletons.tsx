import { cn } from "@/lib/utils";

/** One grey bar that pulses while content loads (same colours as the table skeleton rows). */
export function SkeletonBar({ className }: { className?: string }) {
  return (
    <div
      aria-hidden
      className={cn("h-3.5 animate-pulse rounded bg-[#EAF2FC] motion-reduce:animate-none dark:bg-[#1B304D]", className)}
    />
  );
}

/** A list of cards while loading (orders, loadings, documents): shape of the real rows, so nothing jumps. */
export function CardListSkeleton({ rows = 5, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn("space-y-3", className)} role="status" aria-live="polite" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex items-center gap-3 rounded-xl border border-[#D5E1F2] bg-white px-4 py-3 dark:border-[#2C3B50] dark:bg-[#151F30]">
          <SkeletonBar className="h-4 w-4 rounded" />
          <SkeletonBar className="h-8 w-8 rounded-full" />
          <div className="min-w-0 flex-1 space-y-2">
            <SkeletonBar className={cn("h-4", i % 2 ? "w-48" : "w-64")} />
            <div className="flex flex-wrap gap-3">
              <SkeletonBar className="w-20" />
              <SkeletonBar className="w-24" />
              <SkeletonBar className="w-16" />
              <SkeletonBar className="hidden w-40 sm:block" />
            </div>
          </div>
          <SkeletonBar className="h-8 w-24 rounded-full" />
        </div>
      ))}
      <span className="sr-only">Loading…</span>
    </div>
  );
}

/** A detail page while loading: header line, facts grid, and a table block. */
export function DetailSkeleton({ className }: { className?: string }) {
  return (
    <div className={cn("space-y-4", className)} role="status" aria-label="Loading">
      <div className="rounded-xl border border-[#D5E1F2] bg-white p-5 dark:border-[#2C3B50] dark:bg-[#151F30]">
        <SkeletonBar className="h-5 w-56" />
        <div className="mt-4 grid grid-cols-2 gap-4 md:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="space-y-2">
              <SkeletonBar className="w-20" />
              <SkeletonBar className="h-4 w-32" />
            </div>
          ))}
        </div>
      </div>
      <div className="rounded-xl border border-[#D5E1F2] bg-white p-5 dark:border-[#2C3B50] dark:bg-[#151F30]">
        {Array.from({ length: 5 }).map((_, i) => (
          <div key={i} className="flex gap-4 border-b border-[#EEF2F8] py-3 last:border-0 dark:border-[#2C3B50]">
            <SkeletonBar className="w-28" />
            <SkeletonBar className="w-48" />
            <SkeletonBar className="ml-auto w-20" />
          </div>
        ))}
      </div>
      <span className="sr-only">Loading…</span>
    </div>
  );
}

/** True for the "Loading …" texts lists pass as their empty message while data is on its way. */
export const isLoadingMessage = (message?: string | null) => /^\s*loading/i.test(message || "");
