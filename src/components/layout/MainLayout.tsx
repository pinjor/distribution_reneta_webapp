import { useEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { SidebarProvider, SidebarInset } from "@/components/ui/sidebar";
import { AppSidebar } from "./AppSidebar";
import { AppHeader } from "./AppHeader";
import { PageTitleProvider } from "./pageTitle";
import { useAuth } from "@/contexts/AuthContext";
import { LoadingSpinner } from "@/components/ui/loading-spinner";

interface MainLayoutProps {
  children: React.ReactNode;
}

/** Same login guard as MainLayout, without the sidebar and header, so printed pages show only the document. */
export function PrintLayout({ children }: MainLayoutProps) {
  const { isAuthenticated, isLoading } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      navigate("/login", { replace: true });
    }
  }, [isAuthenticated, isLoading, navigate]);

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (!isAuthenticated) {
    return null;
  }

  return <div className="min-h-screen bg-background p-6 print:bg-white print:p-0">{children}</div>;
}

export function MainLayout({ children }: MainLayoutProps) {
  const { isAuthenticated, isLoading } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const scrollRef = useRef<HTMLDivElement>(null);

  // A new page starts at the top, not at the previous page's scroll position.
  useEffect(() => {
    scrollRef.current?.scrollTo({ top: 0 });
  }, [pathname]);

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      navigate("/login", { replace: true });
    }
  }, [isAuthenticated, isLoading, navigate]);

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (!isAuthenticated) {
    return null;
  }

  return (
    <PageTitleProvider>
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset className="h-svh min-h-0 min-w-0 overflow-hidden">
        <AppHeader />
        <div ref={scrollRef} className="relative flex-1 p-6 overflow-auto bg-gradient-to-br from-background via-brand-tile-from/20 to-background print:p-0 print:bg-white">
          <div className="pointer-events-none absolute inset-0 overflow-hidden print:hidden">
            <div className="absolute -top-24 right-0 h-64 w-64 rounded-full bg-brand-from/5 blur-3xl" />
            <div className="absolute bottom-0 left-1/4 h-48 w-48 rounded-full bg-brand-tile-to/30 blur-3xl" />
          </div>
          <div className="relative flex min-h-0 min-w-0 w-full max-w-full flex-1 flex-col">{children}</div>
        </div>
      </SidebarInset>
    </SidebarProvider>
    </PageTitleProvider>
  );
}
