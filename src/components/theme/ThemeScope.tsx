import type { ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { LayoutGrid } from "lucide-react";
import { cn } from "@/lib/utils";
import { NAVY_TEAL_SCOPE_CLASS } from "@/lib/navyTealTheme";
import { PageHeader } from "@/components/layout/PageHeader";
import { resolvePageIcon, resolvePageTitle } from "@/lib/menuNavigation";

interface ThemeScopeProps {
  children: ReactNode;
  className?: string;
  /** Page header title; defaults to the menu entry for the current location. */
  title?: string;
  subtitle?: string;
  actions?: ReactNode;
  /** Set false for screens that draw their own header. */
  header?: boolean;
}

/**
 * Page shell in the manager's card style (decision 2026-12-09: one design everywhere).
 * Spacing and PageHeader match his screens (e.g. pages/orders, pages/settings/Customers.tsx).
 * The scope class only provides design tokens used by shared form controls.
 */
export function ThemeScope({ children, className, title, subtitle, actions, header = true }: ThemeScopeProps) {
  const { pathname } = useLocation();
  const meta = resolvePageTitle(pathname);
  const icon = resolvePageIcon(pathname) ?? LayoutGrid;
  return (
    <div className={cn(NAVY_TEAL_SCOPE_CLASS, "space-y-6", className)}>
      {header && (
        <PageHeader title={title ?? meta.title} subtitle={subtitle ?? meta.description} icon={icon} actions={actions} />
      )}
      {children}
    </div>
  );
}
