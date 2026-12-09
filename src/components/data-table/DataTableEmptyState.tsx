import { Inbox } from "lucide-react";
import { emptyTipFor } from "@/lib/pageGuides";

interface DataTableEmptyStateProps {
  message?: string;
  colSpan: number;
  /** Show this screen's "what to do next" tip from the guide registry. */
  showTip?: boolean;
}

export function DataTableEmptyState({
  message = "No data available",
  colSpan,
  showTip = false,
}: DataTableEmptyStateProps) {
  const tip = showTip && !/^(loading|could not)/i.test(message) ? emptyTipFor(window.location.pathname) : undefined;
  return (
    <tr>
      <td colSpan={colSpan} className="px-4 py-12 text-center">
        <div className="mx-auto flex max-w-sm flex-col items-center gap-2">
          <span className="flex h-10 w-10 items-center justify-center rounded-full bg-[#EAF2FC] text-[#0C4CA1] dark:bg-[#1B304D] dark:text-[#70ADFF]">
            <Inbox className="h-5 w-5" aria-hidden />
          </span>
          <p className="text-sm font-medium text-[#0B1B33] dark:text-[#F1F5F9]">{message}</p>
          {tip && <p className="text-xs text-[#2C4A73] dark:text-muted-foreground">{tip}</p>}
        </div>
      </td>
    </tr>
  );
}
