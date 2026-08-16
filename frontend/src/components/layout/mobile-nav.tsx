"use client";

import { useAuth } from "@/lib/auth";
import {
  Award,
  BarChart3,
  Compass,
  LayoutDashboard,
  ListTodo,
  MessageCircle,
  User,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const mobileItems = [
  { href: "/dashboard", label: "Home", icon: LayoutDashboard },
  { href: "/roadmap", label: "Roadmap", icon: Compass },
  { href: "/missions", label: "Missions", icon: ListTodo },
  { href: "/progress", label: "Progress", icon: BarChart3 },
  { href: "/nova", label: "Nova", icon: MessageCircle },
  { href: "/achievements", label: "Awards", icon: Award },
  { href: "/profile", label: "Profile", icon: User },
];

export function MobileNav() {
  const pathname = usePathname();
  const { status } = useAuth();

  if (status !== "authenticated") return null;

  return (
    <nav className="fixed bottom-0 left-0 right-0 z-50 border-t border-white/60 bg-white/85 pb-safe backdrop-blur-xl lg:hidden">
      <div className="flex items-center justify-around overflow-x-auto px-2 py-2">
        {mobileItems.map((item) => {
          const isActive = pathname === item.href || pathname.startsWith(`${item.href}/`);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex min-w-[4rem] flex-col items-center gap-1 rounded-lg px-2 py-1.5 text-[10px] font-medium transition-colors ${
                isActive ? "text-emerald-700" : "text-slate-500 hover:text-slate-700"
              }`}
            >
              <item.icon size={20} className={isActive ? "text-emerald-600" : "text-slate-400"} />
              {item.label}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
