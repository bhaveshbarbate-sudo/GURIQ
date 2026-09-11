"use client";

import { useAuth } from "@/lib/auth";
import { GuriqLogo } from "@/components/brand";
import { getInitials } from "@/lib/utils";
import { Bell, Menu, MessageCircle, Search, User } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

function deriveTitle(pathname: string): string {
  const seg = pathname.replace(/^\/+/, "").split("/")[0];
  if (!seg) return "Dashboard";
  return seg.charAt(0).toUpperCase() + seg.slice(1);
}

export function Header() {
  const { user } = useAuth();
  const pathname = usePathname();
  const title = deriveTitle(pathname);

  return (
    <header className="sticky top-0 z-30 h-16 border-b border-slate-200/60 bg-white/80 backdrop-blur-sm">
      <div className="flex h-full items-center gap-3 px-5 lg:px-8">
        {/* Brand + page title (desktop) */}
        <div className="flex items-center gap-3">
          <Link href="/dashboard" aria-label="GURIQ home" className="hidden sm:flex">
            <GuriqLogo className="h-9 w-9" />
          </Link>
          <span className="font-display text-base font-semibold tracking-tight text-slate-900">
            {title}
          </span>
        </div>

        {/* Spacer */}
        <div className="flex-1" />

        {/* Search */}
        <Link
          href="/search"
          aria-label="Search"
          className="flex h-9 w-9 items-center justify-center rounded-lg text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900"
        >
          <Search size={18} />
        </Link>

        {/* Notifications */}
        <Link
          href="/notifications"
          aria-label="Notifications"
          className="relative flex h-9 w-9 items-center justify-center rounded-lg text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900"
        >
          <Bell size={18} />
          <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-emerald-500 ring-2 ring-white" />
        </Link>

        {/* Nova quick action */}
        <Link
          href="/nova"
          aria-label="Open Nova"
          className="hidden sm:flex h-9 w-9 items-center justify-center rounded-lg text-emerald-600 transition-colors hover:bg-emerald-50"
        >
          <MessageCircle size={18} />
        </Link>

        {/* User avatar */}
        <Link
          href="/profile"
          aria-label="Profile"
          className="flex items-center gap-2 rounded-lg pl-1 pr-2 transition-colors hover:bg-slate-100"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-emerald-100 to-cyan-100 text-xs font-semibold text-emerald-700">
            {getInitials(user?.email)}
          </span>
          <span className="hidden text-sm font-medium text-slate-700 md:block">
            {user?.email?.split("@")[0] || "Explorer"}
          </span>
        </Link>
      </div>
    </header>
  );
}