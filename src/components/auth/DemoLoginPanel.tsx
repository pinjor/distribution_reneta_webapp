import { ArrowRight, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { DemoAccount } from "@/lib/demoUsers";

export interface DemoLoginPanelProps {
  accounts: DemoAccount[];
  onSelect: (account: DemoAccount) => void;
  activeRole?: string | null;
  isLoading?: boolean;
}

/**
 * Temporary dev/staging quick sign-in panel for every website role.
 * Controlled by backend DEMO_LOGIN_ENABLED; delete this file when removing demo login.
 */
export function DemoLoginPanel({
  accounts,
  onSelect,
  activeRole = null,
  isLoading = false,
}: DemoLoginPanelProps) {
  if (accounts.length === 0) {
    return null;
  }

  const featureFirstCard = accounts.length % 2 === 1 && accounts[0]?.role === "admin";

  return (
    <section aria-label="Quick demo sign-in" className="mt-7 border-t border-[#D5E1F2] pt-5">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-semibold uppercase tracking-[0.06em] text-[#2C4A73]">
          Quick demo sign-in
        </p>
        <span className="rounded-full bg-[#E7EEF8] px-2.5 py-0.5 text-[11px] font-medium text-[#0C4CA1]">
          Dev / Staging
        </span>
      </div>

      <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
        {accounts.map((account, index) => {
          const isRoleLoading = isLoading && activeRole === account.role;
          const spanFull = featureFirstCard && index === 0;
          const subtitle = spanFull && account.email
            ? `${account.description} · ${account.email}`
            : account.description;
          const tooltipParts = [
            account.role_label,
            account.email || account.name,
            account.depot_name ? `(${account.depot_name})` : null,
          ].filter(Boolean);

          return (
            <button
              key={`${account.role}-${account.id}`}
              type="button"
              title={tooltipParts.join(" — ")}
              onClick={() => onSelect(account)}
              disabled={isLoading}
              className={cn(
                "group flex w-full items-center justify-between gap-2.5 rounded-xl border border-[#D5E1F2] bg-[#F7FAFF] px-3.5 py-2.5 text-left transition-colors hover:border-[#0C4CA1] hover:bg-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0C4CA1]/30 disabled:cursor-not-allowed disabled:opacity-60 dark:border-[#2C3B50] dark:bg-[#1B283B] dark:hover:border-[#70ADFF] dark:hover:bg-[#1B304D]",
                spanFull && "sm:col-span-2",
              )}
            >
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold leading-tight text-[#0B1B33]">
                  {account.role_label}
                </p>
                <p className="mt-0.5 truncate text-xs text-[#2C4A73]">
                  {subtitle}
                </p>
              </div>
              {isRoleLoading ? (
                <Loader2 className="h-4 w-4 shrink-0 animate-spin text-[#0C4CA1]" />
              ) : (
                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-[#0C4CA1] opacity-60 transition-transform group-hover:translate-x-0.5 group-hover:opacity-100" />
              )}
            </button>
          );
        })}
      </div>

      <p className="mt-2.5 text-xs text-[#2C4A73]">
        Delivery role signs in via the LogiCollect mobile app (phone + password).
      </p>
    </section>
  );
}
