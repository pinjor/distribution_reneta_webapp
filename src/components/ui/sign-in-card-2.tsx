import type { FormEvent } from "react";
import { ArrowRight, Eye, EyeOff, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { DemoAccount } from "@/lib/demoUsers";
import { AuthFrame, authButtonClass, authFieldClass } from "@/components/auth/AuthFrame";
import { DemoLoginPanel } from "@/components/auth/DemoLoginPanel";

export interface SignInCardProps {
  email: string;
  password: string;
  onEmailChange: (value: string) => void;
  onPasswordChange: (value: string) => void;
  showPassword: boolean;
  onTogglePassword: () => void;
  rememberMe: boolean;
  onRememberMeChange: (value: boolean) => void;
  isLoading: boolean;
  onSubmit: (e: FormEvent) => void;
  demoAccounts?: DemoAccount[];
  onDemoLogin?: (account: DemoAccount) => void;
  activeDemoRole?: string | null;
  brandName?: string;
  brandSubtitle?: string;
}

const fieldClass = authFieldClass;

export function SignInCard({
  email,
  password,
  onEmailChange,
  onPasswordChange,
  showPassword,
  onTogglePassword,
  rememberMe,
  onRememberMeChange,
  isLoading,
  onSubmit,
  demoAccounts = [],
  onDemoLogin,
  activeDemoRole,
  brandName = "Renata Distribution",
  brandSubtitle = "Depot orders, stock, and collections on one desk.",
}: SignInCardProps) {
  return (
    <AuthFrame brandName={brandName} brandSubtitle={brandSubtitle}>
          <h2 className="text-[1.85rem] font-semibold tracking-[-0.035em] text-[#0B1B33]">
            Sign in
          </h2>
          <p className="mt-1.5 text-sm leading-relaxed text-[#2C4A73]">
            Use the account issued for your depot.
          </p>

          <form onSubmit={onSubmit} className="mt-6 space-y-4">
            <div className="space-y-1.5">
              <label htmlFor="login-email" className="text-sm font-medium text-[#0B1B33]">
                Email
              </label>
              <input
                id="login-email"
                type="email"
                autoComplete="email"
                placeholder="name@renata.com"
                value={email}
                onChange={(e) => onEmailChange(e.target.value)}
                disabled={isLoading}
                required
                className={fieldClass}
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="login-password" className="text-sm font-medium text-[#0B1B33]">
                Password
              </label>
              <div className="relative">
                <input
                  id="login-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  placeholder="Enter password"
                  value={password}
                  onChange={(e) => onPasswordChange(e.target.value)}
                  disabled={isLoading}
                  required
                  className={cn(fieldClass, "pr-11")}
                />
                <button
                  type="button"
                  onClick={onTogglePassword}
                  disabled={isLoading}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-lg text-[#0C4CA1] hover:bg-[#E7EEF8] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0C4CA1]/35"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <label className="flex cursor-pointer items-center gap-2 text-sm text-[#2C4A73]">
              <input
                type="checkbox"
                checked={rememberMe}
                onChange={(e) => onRememberMeChange(e.target.checked)}
                disabled={isLoading}
                className="h-4 w-4 rounded border-[#C5D4EE] accent-[#0C4CA1]"
              />
              Keep me signed in on this desk
            </label>

            <button
              type="submit"
              disabled={isLoading}
              className={authButtonClass}
            >
              {isLoading && !activeDemoRole ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <>
                  Sign in
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </form>

          {demoAccounts.length > 0 && onDemoLogin && (
            <DemoLoginPanel
              accounts={demoAccounts}
              onSelect={onDemoLogin}
              activeRole={activeDemoRole}
              isLoading={isLoading}
            />
          )}

    </AuthFrame>
  );
}

export const Component = SignInCard;
export default SignInCard;
