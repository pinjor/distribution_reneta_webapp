import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, ChevronDown, ChevronUp, Lightbulb } from "lucide-react";
import { Button } from "@/components/ui/button";
import { guideFor } from "@/lib/pageGuides";
import { canAccessMenuPath } from "@/lib/menuNavigation";
import { useAuth } from "@/contexts/AuthContext";
import { FlowStepper } from "@/components/layout/FlowStepper";

const STORE_KEY = "dms.guide.collapsed";

function collapsedPaths(): string[] {
  try {
    return JSON.parse(localStorage.getItem(STORE_KEY) || "[]");
  } catch {
    return [];
  }
}

/**
 * "How this works" strip under the page header: the screen's steps and the usual next screen.
 * Open the first time a user visits a screen; once collapsed it stays collapsed for that screen.
 */
export function PageGuide() {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { permissions } = useAuth();
  const guide = guideFor(pathname);
  const [collapsed, setCollapsed] = useState<string[]>(collapsedPaths);
  if (!guide || guide.steps.length === 0) return null;

  const key = pathname.replace(/\/\d+(?=\/|$)/g, "/:id");
  const isCollapsed = collapsed.includes(key);
  const toggle = () => {
    const nextList = isCollapsed ? collapsed.filter((item) => item !== key) : [...collapsed, key];
    localStorage.setItem(STORE_KEY, JSON.stringify(nextList));
    setCollapsed(nextList);
  };
  const next = guide.next && canAccessMenuPath(guide.next.path, permissions) ? guide.next : undefined;

  return (
    <div className="rounded-xl border border-[#D5E1F2] bg-[#F7FAFE] px-4 py-3 text-[#0B1B33] dark:border-white/10 dark:bg-white/5 dark:text-foreground print:hidden">
      <div className="flex items-center justify-between gap-3">
        <button
          type="button"
          onClick={toggle}
          className="flex min-w-0 items-center gap-2 text-left text-sm font-semibold text-[#0C4CA1] dark:text-[#70ADFF]"
          aria-expanded={!isCollapsed}
        >
          <Lightbulb className="h-4 w-4 shrink-0" aria-hidden />
          How this works
          {isCollapsed ? <ChevronDown className="h-4 w-4" aria-hidden /> : <ChevronUp className="h-4 w-4" aria-hidden />}
        </button>
        {next && (
          <Button
            size="sm"
            variant="outline"
            className="h-8 shrink-0 border-[#0C4CA1] bg-white text-xs font-semibold text-[#0C4CA1] hover:bg-[#E7EEF8] hover:text-[#08357A]"
            onClick={() => navigate(next.path)}
          >
            Next: {next.label}
            <ArrowRight className="ml-1.5 h-3.5 w-3.5" />
          </Button>
        )}
      </div>
      <div className="mt-2">
        <FlowStepper pathname={pathname} />
      </div>
      {!isCollapsed && (
        <ol className="mt-2 grid gap-1.5 text-sm leading-relaxed text-[#2C4A73] dark:text-muted-foreground sm:grid-cols-2 xl:grid-cols-3">
          {guide.steps.map((step, index) => (
            <li key={step} className="flex gap-2">
              <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#0C4CA1] text-[11px] font-semibold text-white">
                {index + 1}
              </span>
              <span>{step}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
