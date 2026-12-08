"use client";

import { useAuth } from "@/lib/auth";
import { GuriqLogo } from "@/components/brand";
import { getInitials } from "@/lib/utils";
import { Menu, Bell, Settings, User, LogOut, Search, ChevronDown } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, useRef, useEffect } from "react";
import { cn } from "@/lib/utils";

function deriveTitle(pathname: string): string {
  const seg = pathname.replace(/^\/+/, "").split("/")[0];
  if (!seg) return "Dashboard";
  const titles: Record<string, string> = {
    dashboard: "Dashboard",
    roadmap: "My Roadmap",
    missions: "Missions",
    content: "Library",
    progress: "Progress",
    nova: "Nova",
    achievements: "Achievements",
    profile: "Profile",
    settings: "Settings",
    help: "Help & Support",
  };
  return titles[seg] || seg.charAt(0).toUpperCase() + seg.slice(1);
}

export function Header() {
  const { user, logout } = useAuth();
  const pathname = usePathname();
  const title = deriveTitle(pathname);
  const [showUserMenu, setShowUserMenu] = useState(false);
  const [showNotifications, setShowNotifications] = useState(false);
  const userMenuRef = useRef<HTMLDivElement>(null);
  const notificationsRef = useRef<HTMLDivElement>(null);

  const isPublic = pathname === "/" || pathname === "/login" || pathname === "/signup";

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (userMenuRef.current && !userMenuRef.current.contains(event.target as Node)) {
        setShowUserMenu(false);
      }
      if (notificationsRef.current && !notificationsRef.current.contains(event.target as Node)) {
        setShowNotifications(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  return (
    <header
      className={cn(
        "sticky top-0 z-30 border-b transition-all duration-200",
        isPublic ? "border-transparent" : "border-slate-200/70"
      )}
    >
      <div
        className={cn(
          "flex h-16 items-center gap-4 px-5 lg:px-8",
          isPublic ? "bg-transparent" : "bg-white"
        )}
      >
        {/* Mobile menu toggle */}
        <button
          className="lg:hidden p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-900 transition-colors"
          aria-label="Open navigation"
        >
          <Menu size={22} />
        </button>

        {/* Brand + page title */}
        <div className="flex items-center gap-3 min-w-0">
          <Link href="/dashboard" aria-label="GURIQ home" className="hidden sm:block">
            <GuriqLogo className="h-8 w-8" />
          </Link>
          <span className="font-display text-lg font-bold tracking-tight text-deep-forest">
            {title}
          </span>
        </div>

        {/* Search */}
        <div className="relative flex-1 max-w-md ml-2 hidden md:block">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" aria-hidden="true" />
          <input
            type="search"
            placeholder="Search your progress, skills, or achievements..."
            className="w-full rounded-full border border-slate-200 bg-white/90 py-2 pl-9 pr-4 text-sm text-slate-700 placeholder:text-slate-400 focus:border-emerald focus:outline-none focus:ring-2 focus:ring-emerald/15"
          />
        </div>

        {/* Spacer */}
        <div className="flex-1 md:flex-none" />

        {/* Notifications */}
        <div className="relative" ref={notificationsRef}>
          <button
            onClick={() => setShowNotifications(!showNotifications)}
            className="relative flex h-10 w-10 items-center justify-center rounded-full bg-white/70 text-slate-600 ring-1 ring-slate-200 transition-colors hover:bg-white"
            aria-label="Notifications"
            aria-expanded={showNotifications}
          >
            <Bell size={18} />
            <span className="absolute -top-1 -right-1 flex h-5 w-5 items-center justify-center rounded-full bg-emerald text-white text-[10px] font-bold ring-2 ring-white">
              3
            </span>
          </button>
          {showNotifications && (
            <div className="absolute right-0 mt-2 w-80 rounded-2xl border border-slate-200 bg-white py-2 shadow-xl" role="menu">
              <div className="px-4 py-2 border-b border-slate-100">
                <h3 className="font-semibold text-slate-900">Notifications</h3>
              </div>
              <div className="py-2">
                <div className="px-4 py-3 hover:bg-slate-50">
                  <p className="text-sm font-medium text-slate-800">Welcome to GURIQ!</p>
                  <p className="text-xs text-slate-500">Your journey starts here.</p>
                </div>
                <div className="px-4 py-3 hover:bg-slate-50">
                  <p className="text-sm font-medium text-slate-800">New mission available</p>
                  <p className="text-xs text-slate-500">Complete your roadmap setup.</p>
                </div>
                <div className="px-4 py-3 hover:bg-slate-50">
                  <p className="text-sm font-medium text-slate-800">Nova has insights for you</p>
                  <p className="text-xs text-slate-500">Check your progress this week.</p>
                </div>
              </div>
              <div className="px-4 py-2 border-t border-slate-100">
                <Link href="/notifications" className="text-sm font-medium text-emerald-700 hover:underline">
                  View all notifications
                </Link>
              </div>
            </div>
          )}
        </div>

        {/* Settings */}
        <Link
          href="/settings"
          className="hidden sm:flex h-10 w-10 items-center justify-center rounded-full bg-white/70 text-slate-600 ring-1 ring-slate-200 transition-colors hover:bg-white"
          aria-label="Settings"
        >
          <Settings size={18} />
        </Link>

        {/* User avatar dropdown */}
        <div className="relative" ref={userMenuRef}>
          <button
            onClick={() => setShowUserMenu(!showUserMenu)}
            className="flex items-center gap-2 rounded-full p-1 pr-2 transition-colors hover:bg-slate-100"
            aria-label="User menu"
            aria-expanded={showUserMenu}
            aria-haspopup="true"
          >
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-forest-green text-white text-xs font-bold">
              {getInitials(user?.email)}
            </div>
            <ChevronDown size={16} className="hidden text-slate-500 md:block" />
          </button>

          {showUserMenu && (
            <div className="absolute right-0 mt-2 w-48 rounded-2xl border border-slate-200 bg-white py-2 shadow-xl" role="menu">
              <div className="px-4 py-3 border-b border-slate-100">
                <p className="text-sm font-medium text-slate-900 truncate">{user?.email?.split("@")[0] || "Explorer"}</p>
                <p className="text-xs text-slate-500 truncate">{user?.email}</p>
              </div>
              <Link
                href="/profile"
                className="flex items-center gap-3 px-4 py-2.5 text-sm text-slate-600 hover:bg-slate-50"
                role="menuitem"
              >
                <User size={16} />
                Profile
              </Link>
              <Link
                href="/settings"
                className="flex items-center gap-3 px-4 py-2.5 text-sm text-slate-600 hover:bg-slate-50"
                role="menuitem"
              >
                <Settings size={16} />
                Settings
              </Link>
              <hr className="my-2 border-slate-100" />
              <button
                onClick={logout}
                className="flex w-full items-center gap-3 px-4 py-2.5 text-sm text-danger hover:bg-danger/10"
                role="menuitem"
              >
                <LogOut size={16} />
                Log out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
