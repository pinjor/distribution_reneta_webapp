import { LucideIcon } from "lucide-react";
import { useLocation } from "react-router-dom";
import { menuItemForPath } from "@/lib/menuNavigation";
import { PageGuide } from "@/components/layout/PageGuide";
import { usePublishPageTitle } from "@/components/layout/pageTitle";
import { cn } from "@/lib/utils";

export type PageHeaderVariant =
  | "sky"
  | "violet"
  | "blue"
  | "indigo"
  | "emerald"
  | "teal"
  | "cyan"
  | "orange"
  | "amber"
  | "rose"
  | "slate"
  | "fuchsia";

export interface PageHeaderProps {
  title: string;
  subtitle?: string;
  /** Kept for existing call sites; the title is shown in the top bar without an icon. */
  icon?: LucideIcon;
  variant?: PageHeaderVariant;
  actions?: React.ReactNode;
  footer?: React.ReactNode;
  eyebrow?: string;
  className?: string;
  /** Menu screens show the menu's title and description (same names everywhere). Set false for a form mode. */
  menuTitle?: boolean;
  /** Show the "How this works" strip under the title (default true). */
  guide?: boolean;
}

/**
 * The page title goes to the top bar (no title card on the page).
 * What stays on the page: the page's own buttons, as a plain row, and the "How this works" strip.
 */
export function PageHeader({
  title,
  subtitle,
  actions,
  footer,
  className,
  menuTitle = true,
  guide = true,
}: PageHeaderProps) {
  const { pathname } = useLocation();
  const menuItem = menuTitle ? menuItemForPath(pathname) : undefined;
  const shownTitle = menuItem ? menuItem.title.replace(/^\d+\.\s*/, "") : title;
  const shownSubtitle = menuItem?.description ?? subtitle;
  usePublishPageTitle(shownTitle, shownSubtitle);

  return (
    <>
      {(actions || footer) && (
        <div className={cn("flex flex-col gap-3", className)}>
          {actions && <div className="flex flex-wrap items-center justify-end gap-2">{actions}</div>}
          {footer && <div>{footer}</div>}
        </div>
      )}
      {guide && <PageGuide />}
    </>
  );
}
