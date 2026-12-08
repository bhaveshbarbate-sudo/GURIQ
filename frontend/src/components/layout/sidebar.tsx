"use client";

import { GuriqLogo } from "@/components/brand";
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
import { cn } from "@/lib/utils";

const navItems = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/roadmap", label: "My Roadmap", icon: Compass },
  { href: "/missions", label: "Missions", icon: ListTodo },
  { href: "/content/skills", label: "Library", icon: BookOpen },
  { href: "/nova", label: "Nova", icon: Sparkles },
  { href: "/progress", label: "Progress", icon: BarChart3 },
];

export function Sidebar() {
  const pathname = usePathname();
  const { user, logout } = useAuth();

  const isActive = (href: string) =>
    pathname === href || pathname.startsWith(`${href}/`);

  return (
    <aside
      className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-40 lg:flex lg:w-[250px] lg:h-full lg:flex-col bg-deep-forest border-r border-black/20"
      aria-label="Main navigation"
    >
      {/* Brand */}
      <div className="flex items-center px-5 pb-4 pt-5 border-b border-white/10">
        <Link href="/dashboard" aria-label="GURIQ home" className="block">
          <GuriqLogo onDark showTagline className="flex-col gap-1" />
        </Link>
      </div>

      {/* Navigation rail */}
      <nav className="flex-1 space-y-0.5 px-3 py-4 overflow-y-auto">
        {navItems.map((item) => {
          const active = isActive(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "group relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-all duration-150",
                active
                  ? "bg-white/10 text-white"
                  : "text-white/60 hover:bg-white/5 hover:text-white"
              )}
            >
              {active && (
                <span className="absolute left-0 top-1/2 -translate-y-1/2 h-6 w-0.5 rounded-r bg-emerald" aria-hidden="true" />
              )}
              <item.icon
                size={18}
                className={cn(
                  "flex-shrink-0",
                  active ? "text-emerald-400" : "text-white/60 group-hover:text-white"
                )}
                aria-hidden="true"
              />
              {item.label}
            </Link>
          );
        })}
      </nav>

      {/* User + logout */}
      <div className="px-4 pb-4 border-t border-white/10">
        <button
          type="button"
          onClick={logout}
          className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-white/60 transition-colors hover:bg-white/5 hover:text-white"
        >
          <div className="flex h-9 w-9 items-center justify-center rounded-full bg-white/10 text-white text-xs font-bold">
            {getInitials(user?.email)}
          </div>
          <span className="flex-1 truncate text-left">{user?.email?.split("@")[0] || "Explorer"}</span>
          <LogOut size={16} className="text-white/60" aria-hidden="true" />
        </button>
      </div>
    </aside>
  );
}
