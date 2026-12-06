import { createContext, useContext, useState, useEffect, ReactNode, useCallback } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { apiEndpoints } from "@/lib/api";

export interface UserDepot {
  id: number;
  name: string;
  code: string;
  address?: string;
  city?: string;
  state?: string;
  phone?: string;
  email?: string;
}

export interface User {
  id: number;
  employee_id: string;
  email: string;
  first_name: string;
  last_name?: string;
  role: string;
  department?: string;
  designation?: string;
  phone?: string;
  depot_id?: number;
  depot?: UserDepot | null;
}

interface AuthContextType {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  /** Permission codes of the signed-in user (from /api/auth/permissions); null until loaded. */
  permissions: string[] | null;
  hasPermission: (code: string) => boolean;
  login: (token: string, user: User, rememberMe?: boolean) => void;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

function persistUser(userData: User) {
  localStorage.setItem("user", JSON.stringify(userData));
}

function readStoredPermissions(): string[] | null {
  try {
    const raw = localStorage.getItem("permissions");
    const parsed = raw ? JSON.parse(raw) : null;
    return Array.isArray(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

function getStoredToken(): { token: string | null; storage: Storage | null } {
  const local = localStorage.getItem("token");
  if (local) return { token: local, storage: localStorage };
  const session = sessionStorage.getItem("token");
  if (session) return { token: session, storage: sessionStorage };
  return { token: null, storage: null };
}

/** Expiry (ms since epoch) from a JWT, or null if it cannot be read. */
function tokenExpiry(token: string): number | null {
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return typeof payload.exp === "number" ? payload.exp * 1000 : null;
  } catch {
    return null;
  }
}

/** Only an auth failure (401) or a blocked/inactive account (403) ends the session; network or server errors do not. */
function isAuthFailure(error: unknown): boolean {
  const status = (error as { status?: number } | null)?.status;
  return status === 401 || status === 403;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [permissions, setPermissions] = useState<string[] | null>(() => readStoredPermissions());
  const [isLoading, setIsLoading] = useState(true);

  const logout = useCallback(() => {
    localStorage.removeItem("token");
    sessionStorage.removeItem("token");
    localStorage.removeItem("user");
    localStorage.removeItem("permissions");
    setUser(null);
    setPermissions(null);
    // Never show the previous user's cached data to the next user on this browser.
    queryClient.clear();
  }, [queryClient]);

  const loadPermissions = useCallback(async () => {
    try {
      const result = await apiEndpoints.auth.permissions();
      const codes: string[] = Array.isArray(result?.permissions) ? result.permissions : [];
      setPermissions(codes);
      localStorage.setItem("permissions", JSON.stringify(codes));
    } catch (error) {
      console.error("Failed to load permissions:", error);
    }
  }, []);

  const refreshUser = useCallback(async () => {
    const token = localStorage.getItem("token") || sessionStorage.getItem("token");
    if (!token) {
      setUser(null);
      return;
    }
    try {
      const profile = await apiEndpoints.auth.me();
      setUser(profile);
      persistUser(profile);
      await loadPermissions();
    } catch (error) {
      console.error("Failed to refresh profile:", error);
      if (isAuthFailure(error)) {
        logout();
      }
    }
  }, [logout, loadPermissions]);

  useEffect(() => {
    const checkAuth = async () => {
      const token = localStorage.getItem("token") || sessionStorage.getItem("token");
      const storedUser = localStorage.getItem("user");

      if (!token) {
        setIsLoading(false);
        return;
      }

      if (storedUser) {
        try {
          setUser(JSON.parse(storedUser));
        } catch {
          logout();
        }
      }

      await refreshUser();
      setIsLoading(false);
    };

    checkAuth();
  }, [logout, refreshUser]);

  // Renew a short-lived session token shortly before it expires, while the app is open.
  useEffect(() => {
    if (!user) return;
    const { token, storage } = getStoredToken();
    if (!token || !storage) return;
    const expiresAt = tokenExpiry(token);
    if (!expiresAt) return;
    const remaining = expiresAt - Date.now();
    // Remember-me tokens are long-lived; renewing them would shorten them.
    if (remaining > 2 * 60 * 60 * 1000) return;
    const delay = Math.max(remaining - 5 * 60 * 1000, 10 * 1000);
    const timer = window.setTimeout(async () => {
      try {
        const result = await apiEndpoints.auth.refresh();
        if (result?.access_token) {
          storage.setItem("token", result.access_token);
          setUser((current) => (current ? { ...current } : current));
        }
      } catch (error) {
        console.error("Token refresh failed:", error);
        if (isAuthFailure(error)) logout();
      }
    }, delay);
    return () => window.clearTimeout(timer);
  }, [user, logout]);

  const login = (token: string, userData: User, rememberMe = false) => {
    queryClient.clear();
    if (rememberMe) {
      localStorage.setItem("token", token);
      sessionStorage.removeItem("token");
    } else {
      sessionStorage.setItem("token", token);
      localStorage.removeItem("token");
    }
    persistUser(userData);
    setUser(userData);
    void loadPermissions();
  };

  const hasPermission = useCallback(
    (code: string) => (permissions ? permissions.includes(code) : false),
    [permissions],
  );

  return (
    <AuthContext.Provider
      value={{ user, isAuthenticated: !!user, isLoading, permissions, hasPermission, login, logout, refreshUser }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}

export function getUserDisplayName(user: User | null): string {
  if (!user) return "User";
  return [user.first_name, user.last_name].filter(Boolean).join(" ");
}

export function getUserInitials(user: User | null): string {
  if (!user) return "U";
  const first = user.first_name?.[0] ?? "";
  const last = user.last_name?.[0] ?? "";
  return (first + last).toUpperCase() || "U";
}

export function formatRoleLabel(role?: string): string {
  if (!role) return "User";
  return role.charAt(0).toUpperCase() + role.slice(1);
}
