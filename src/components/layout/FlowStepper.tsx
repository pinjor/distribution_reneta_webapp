import { Fragment, useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { canAccessMenuPath } from "@/lib/menuNavigation";
import { useAuth } from "@/contexts/AuthContext";

type FlowStep = { label: string; path?: string };

/** The two main flows. A step without a path happens outside the web app (the delivery app). */
export const FLOWS: Record<string, FlowStep[]> = {
  "Order to cash": [
    { label: "Create order", path: "/orders/new" },
    { label: "Review & validate", path: "/orders" },
    { label: "Print memos & assign", path: "/orders/route-wise" },
    { label: "Delivery (app)" },
    { label: "Approve deliveries", path: "/orders/assigned" },
    { label: "Approve collections", path: "/orders/collection-approval" },
    { label: "Deposits", path: "/billing/deposits" },
    { label: "Reconciliation", path: "/distribution/reconciliation" },
  ],
  "Stock": [
    { label: "Receive from factory", path: "/receive/factory" },
    { label: "All receipts (approve)", path: "/receive/list" },
    { label: "Stock on hand", path: "/warehouse/maintenance" },
    { label: "New adjustment", path: "/warehouse/adjustment/new" },
    { label: "Approve adjustments", path: "/warehouse/adjustment/request" },
  ],
};

export function flowFor(pathname: string): [string, FlowStep[]] | undefined {
  const path = pathname.replace(/\/+$/, "") || "/";
  return Object.entries(FLOWS).find(([, steps]) => steps.some((step) => step.path === path));
}

/** Where this screen sits in its flow; steps the user may open are clickable. */
export function FlowStepper({ pathname, className }: { pathname: string; className?: string }) {
  const navigate = useNavigate();
  const navRef = useRef<HTMLElement>(null);
  // One line that scrolls sideways when narrow; keep the current step in view.
  useEffect(() => {
    const nav = navRef.current;
    const active = nav?.querySelector<HTMLElement>("[aria-current=step]");
    if (nav && active) nav.scrollLeft = active.offsetLeft - nav.clientWidth / 2 + active.offsetWidth / 2;
  }, [pathname]);
  const { permissions } = useAuth();
  const flow = flowFor(pathname);
  if (!flow) return null;
  const [name, steps] = flow;
  const current = pathname.replace(/\/+$/, "");

  return (
    <nav
      ref={navRef}
      aria-label={`${name} steps`}
      className={cn("relative flex items-center gap-1 overflow-x-auto whitespace-nowrap text-xs [scrollbar-width:none] [&::-webkit-scrollbar]:hidden", className)}
    >
      <span className="mr-1 shrink-0 font-semibold text-[#2C4A73] dark:text-muted-foreground">{name}:</span>
      {steps.map((step, index) => {
        const active = step.path === current;
        const open = step.path && !active && canAccessMenuPath(step.path, permissions);
        return (
          <Fragment key={step.label}>
            {index > 0 && <ChevronRight className="h-3 w-3 shrink-0 text-[#8AA0BE]" aria-hidden />}
            <button
              type="button"
              disabled={!open}
              onClick={() => step.path && navigate(step.path)}
              aria-current={active ? "step" : undefined}
              className={cn(
                "shrink-0 rounded-full px-2 py-0.5",
                active
                  ? "bg-[#0C4CA1] font-semibold text-white"
                  : open
                    ? "text-[#0C4CA1] hover:bg-[#E7EEF8]"
                    : "cursor-default text-[#8AA0BE]",
              )}
            >
              {index + 1}. {step.label}
            </button>
          </Fragment>
        );
      })}
    </nav>
  );
}
