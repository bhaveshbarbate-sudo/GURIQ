"use client";

import { GuriqLogo } from "@/components/brand";
import { useAuth } from "@/lib/auth";
import { getInitials } from "@/lib/utils";
import {
  Award,
  BarChart3,
  BookOpen,
  Compass,
  LayoutDashboard,
  ListTodo,
  LogOut,
  MessageCircle,
  User,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const navGroups = [
  {
    label: "Grow",
    items: [
      { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
      { href: "/roadmap", label: "Roadmap", icon: Compass },
      { href: "/missions", label: "Today's Missions", icon: ListTodo },
    ],
  },
  {
    label: "Learn",
    items: [
      { href: "/content/skills", label: "Content", icon: BookOpen },
    ],
  },
  {
    label: "Understand",
    items: [
      { href: "/progress", label: "Progress", icon: BarChart3 },
      { href: "/nova", label: "Nova", icon: MessageCircle },
      { href: "/achievements", label: "Achievements", icon: Award },
    ],
  },
  {
    label: "You",
    items: [
      { href: "/profile", label: "Profile", icon: User },
    ],
  },
];

export function Sidebar() {
  const pathname = usePathname();
  const { user, logout } = useAuth();

  return (
    <aside
      className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-40 lg:flex lg:w-72 lg:h-full lg:flex-col lg:border-r lg:border-slate-100/60 lg:bg-white"
    >
      {/* Brand */}
      <div className="flex h-16 items-center border-b border-slate-100/30 px-6">
        <Link href="/" aria-label="GURIQ home">
          <GuriqLogo className="h-9 w-9" />
        </Link>
      </div>

      {/* Navigation groups */}
      <nav className="flex-1 space-y-1 px-4 py-6">
        {navGroups.map((group) => {
          const isGroupActive = group.items.some(
            (item) =>
              pathname === item.href || pathname.startsWith(`${item.href}/`)
          );

          return (
            <div
              key={group.label}
              className={`relative flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium transition-all duration-150 ${
                isGroupActive
                  ? "text-emerald-700"
                  : "text-slate-500 hover:bg-slate-100 hover:text-slate-700"
              }`}
            >
              <span
                className={`absolute left-0 top-1/2 h-4 w-0.5 rounded-full transition-all duration-200 ${
                  isGroupActive ? "bg-emerald-600" : "bg-transparent"
                }`}
                aria-hidden="true"
              />
              <span className="pl-1">{group.label}</span>
            </div>
          );
        })}
      </nav>

      {/* Navigation items within groups */}
      <nav className="space-y-1 px-4">
        {navGroups.flatMap((group) =>
          group.items.map((item) => {
            const isActive =
              pathname === item.href || pathname.startsWith(`${item.href}/`);

            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={isActive ? "page" : undefined}
                className={`group relative flex items-center gap-3 rounded-xl px-4 py-3 text-sm font-medium transition-all duration-150 ${
                  isActive
                    ? "text-emerald-800 after:absolute after:left-0 after:h-full after:w-0.5 after:bg-emerald-600 after:transition-all after:duration-200"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <item.icon
                  size={18}
                  className={
                    isActive
                      ? "text-emerald-600"
                      : "text-slate-400 group-hover:text-slate-500"
                  }
                />
                {item.label}
              </Link>
            );
          })
        )}
      </nav>

      {/* User info and logout */}
      <div className="border-t border-slate-100/30 p-4">
        <div className="mb-3 flex items-center gap-3 rounded-xl bg-slate-50/70 p-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-gradient-to-br from-emerald-100 to-cyan-100 text-sm font-bold text-emerald-700">
            {getInitials(user?.email)}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-slate-900">
              {user?.email?.split("@")[0] || "Explorer"}
            </p>
            <p className="truncate text-xs text-slate-500">
              {user?.email ?? "Guest"}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={logout}
          className="flex w-full items-center gap-3 rounded-xl px-4 py-2.5 text-sm font-medium text-slate-600 transition-colors hover:bg-rose-50 hover:text-rose-700"
        >
          <LogOut size={18} />
          Log out
        </button>
      </div>
    </aside>
  );
}
