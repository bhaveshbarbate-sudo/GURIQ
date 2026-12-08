"use client";

import { useAuth } from "@/lib/auth";
import { getInitials } from "@/lib/utils";
import {
  BarChart3,
  BookOpen,
  Compass,
  HelpCircle,
  LayoutDashboard,
  ListTodo,
  LogOut,
  Sparkles,
  Settings,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, useEffect, useRef } from "react";
import { cn } from "@/lib/utils";

const navItems = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/roadmap", label: "My Roadmap", icon: Compass },
  { href: "/missions", label: "Missions", icon: ListTodo },
  { href: "/content/skills", label: "Library", icon: BookOpen },
  { href: "/progress", label: "Progress", icon: BarChart3 },
  { href: "/nova", label: "Nova", icon: Sparkles },
  { href: "/settings", label: "Settings", icon: Settings },
  { href: "/help", label: "Help & Support", icon: HelpCircle },
];

export function MobileNav() {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  return (
    <>
      {/* Bottom tab bar (always visible on mobile) */}
      <nav
        className="fixed bottom-0 left-0 right-0 z-30 border-t border-black/20 bg-forest-green/95 backdrop-blur-sm lg:hidden"
        aria-label="Mobile navigation"
      >
        <div className="flex h-16 items-center justify-around px-2">
          {["/dashboard", "/missions", "/nova", "/progress"].map((href) => {
            const isActive = pathname === href || pathname.startsWith(`${href}/`);
            const item = navItems.find((i) => i.href === href);
            if (!item) return null;

            return (
              <Link
                key={href}
                href={href}
                className={cn(
                  "flex flex-col items-center justify-center gap-1 py-2 px-3 rounded-lg transition-colors",
                  isActive
                    ? "text-emerald-300"
                    : "text-white/60 hover:text-white"
                )}
                aria-current={isActive ? "page" : undefined}
              >
                <item.icon size={22} />
                <span className="text-[10px] font-medium">{item.label}</span>
              </Link>
            );
          })}
        </div>
      </nav>

      {/* Menu button overlay for additional items */}
      <button
        onClick={() => setOpen(true)}
        className="fixed bottom-20 right-4 z-30 flex h-12 w-12 items-center justify-center rounded-full bg-primary text-on-primary shadow-lg lg:hidden"
        aria-label="Open menu"
        aria-expanded={open}
      >
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
          <path d="M12 5V19M5 12H19" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        </svg>
      </button>

      {/* Slide-out drawer for full navigation */}
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div className="absolute inset-0 bg-deep-forest/60 backdrop-blur-sm" onClick={() => setOpen(false)} />
          <div
            ref={menuRef}
            className="absolute right-0 top-0 h-full w-80 bg-background-dark p-6 shadow-2xl overflow-y-auto"
          >
            <div className="mb-6 flex items-center justify-between">
              <span className="font-display text-xl font-bold text-on-dark">Menu</span>
              <button
                onClick={() => setOpen(false)}
                className="p-2 rounded-lg text-on-dark-muted hover:bg-white/10"
                aria-label="Close menu"
              >
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path d="M18 6L6 18M6 6L18 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
                </svg>
              </button>
            </div>

            <ul className="space-y-1" role="list">
              {navItems.map((item) => {
                const isActive = pathname === item.href || pathname.startsWith(`${item.href}/`);
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      className={cn(
                        "group flex items-center gap-3 rounded-lg px-3 py-3 text-sm font-medium transition-colors",
                        isActive
                          ? "bg-primary/15 text-emerald"
                          : "text-on-dark-muted hover:bg-white/10 hover:text-on-dark"
                      )}
                      onClick={() => setOpen(false)}
                      aria-current={isActive ? "page" : undefined}
                    >
                      <item.icon
                        size={20}
                        className={cn(
                          isActive ? "text-emerald" : "text-on-dark-muted group-hover:text-on-dark"
                        )}
                        aria-hidden="true"
                      />
                      {item.label}
                    </Link>
                  </li>
                );
              })}
            </ul>

            <div className="mt-8 pt-8 border-t border-border-dark">
              <div className="mb-4 flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-full bg-primary text-on-primary text-sm font-bold">
                  {getInitials(user?.email)}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-on-dark">
                    {user?.email?.split("@")[0] || "Explorer"}
                  </p>
                  <p className="truncate text-xs text-on-dark-muted">
                    {user?.email ?? "Guest"}
                  </p>
                </div>
              </div>
              <button
                onClick={() => {
                  setOpen(false);
                  logout();
                }}
                className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-on-dark-muted transition-colors hover:bg-danger/10 hover:text-danger"
              >
                <LogOut size={18} aria-hidden="true" />
                Log out
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}