import { Inbox, Plus } from "lucide-react";
import { useLocation } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { emptyTipFor } from "@/lib/pageGuides";

interface EmptyStateProps {
  message: string;
  /** Show the screen's tip from the guide registry (off while searching or filtering). */
  showTip?: boolean;
  action?: { label: string; onClick: () => void };
}

/** An empty list as a card: what is missing, what to do about it, and the button to do it. */
export function EmptyState({ message, showTip = true, action }: EmptyStateProps) {
  const { pathname } = useLocation();
  const tip = showTip ? emptyTipFor(pathname) : undefined;
  return (
    <Card className="card-elevated overflow-hidden border border-[#D5E1F2] bg-white">
      <CardContent className="flex flex-col items-center gap-2 py-14 text-center">
        <span className="flex h-10 w-10 items-center justify-center rounded-full bg-[#EAF2FC] text-[#0C4CA1] dark:bg-[#1B304D] dark:text-[#70ADFF]">
          <Inbox className="h-5 w-5" aria-hidden />
        </span>
        <p className="text-sm font-medium text-[#0B1B33] dark:text-[#F1F5F9]">{message}</p>
        {tip && <p className="max-w-md text-xs text-[#2C4A73] dark:text-muted-foreground">{tip}</p>}
        {action && (
          <Button className="mt-2 gap-2 bg-[#0C4CA1] text-white hover:bg-[#08357A]" onClick={action.onClick}>
            <Plus className="h-4 w-4" />
            {action.label}
          </Button>
        )}
      </CardContent>
    </Card>
  );
}
