"use client";

import { GuriqLogo } from "@/components/brand";
import { useAuth } from "@/lib/auth";
import { getInitials } from "@/lib/utils";
import {
  Award,
  BarChart3,
  Compass,
  LayoutDashboard,
  ListTodo,
  LogOut,
  MessageCircle,
  User,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const navItems = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/roadmap", label: "Roadmap", icon: Compass },
  { href: "/missions", label: "Today's Missions", icon: ListTodo },
  { href: "/progress", label: "Progress", icon: BarChart3 },
  { href: "/nova", label: "Nova", icon: MessageCircle },
  { href: "/achievements", label: "Achievements", icon: Award },
  { href: "/profile", label: "Profile", icon: User },
];

export function Sidebar() {
  const pathname = usePathname();
  const { user, logout } = useAuth();

  return (
    <aside className="flex h-full w-64 flex-col border-r border-white/50 bg-white/70 backdrop-blur-lg lg:flex">
      {/* Brand */}
      <div className="flex h-16 items-center border-b border-slate-100 px-6">
        <Link href="/" aria-label="GURIQ home">
          <GuriqLogo />
        </Link>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-1 px-4 py-6">
        {navItems.map((item) => {
          const isActive = pathname === item.href || pathname.startsWith(`${item.href}/`);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`group flex items-center gap-3 rounded-xl px-4 py-3 text-sm font-medium transition-all duration-200 ${
                isActive
                  ? "bg-emerald-50/80 text-emerald-800 shadow-sm"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              <item.icon
                size={18}
                className={isActive ? "text-emerald-600" : "text-slate-400 group-hover:text-slate-600"}
              />
              {item.label}
            </Link>
          );
        })}
      </nav>

      {/* User section */}
      <div className="border-t border-slate-100 p-4">
        <div className="mb-3 flex items-center gap-3 rounded-xl bg-slate-50/70 p-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-gradient-to-br from-emerald-100 to-cyan-100 text-sm font-bold text-emerald-700">
            {getInitials(user?.email)}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-slate-900">
              {user?.email.split("@")[0] || "Explorer"}
            </p>
            <p className="truncate text-xs text-slate-500">{user?.email}</p>
          </div>
        </div>
        <button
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