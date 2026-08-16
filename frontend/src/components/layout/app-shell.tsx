"use client";

import { useAuth } from "@/lib/auth";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { usePathname } from "next/navigation";
import { MobileNav } from "./mobile-nav";
import { Sidebar } from "./sidebar";

/** Routes that always render with public chrome (no sidebar / bottom nav). */
const PUBLIC_ROUTES = new Set(["/", "/login", "/signup"]);

export function AppShell({ children }: { children: React.ReactNode }) {
  const { status } = useAuth();
  const pathname = usePathname();

  const isPublic = PUBLIC_ROUTES.has(pathname);

  // Public routes render immediately — never gate the landing/auth pages
  // behind the auth bootstrap.
  if (isPublic) {
    return <>{children}</>;
  }

  if (status === "loading") {
    return (
      <div className="grid min-h-screen place-items-center bg-sand-50">
        <LoadingSpinner size="lg" label="Starting GURIQ…" />
      </div>
    );
  }

  if (status === "unauthenticated") {
    return <>{children}</>;
  }

  return (
    <div className="min-h-screen bg-sand-50/60">
      <Sidebar />
      <main className="min-h-screen pb-24 transition-all duration-200 lg:ml-64 lg:pb-0">
        <div className="mx-auto max-w-6xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">{children}</div>
      </main>
      <MobileNav />
    </div>
  );
}
