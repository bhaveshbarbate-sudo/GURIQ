"use client";

import { NovaChat } from "@/components/nova-chat";
import { useAuth } from "@/lib/auth";
import { MessageCircle, X } from "lucide-react";
import { usePathname } from "next/navigation";
import { useState } from "react";

const PUBLIC_ROUTES = new Set(["/", "/login", "/signup"]);

export function FloatingNova() {
  const [open, setOpen] = useState(false);
  const { status } = useAuth();
  const pathname = usePathname();

  if (status !== "authenticated" || PUBLIC_ROUTES.has(pathname)) return null;

  return (
    <div className="fixed bottom-20 right-4 z-40 lg:bottom-6 lg:right-6">
      {open && (
        <div className="mb-3 w-[min(92vw,380px)] origin-bottom-right animate-in fade-in zoom-in-95 duration-200">
          <NovaChat className="h-[480px]" />
        </div>
      )}
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex h-12 w-12 items-center justify-center rounded-full bg-gradient-to-br from-emerald-500 to-cyan-500 text-white shadow-lg shadow-emerald-500/25 transition-transform hover:scale-105 focus:outline-none focus:ring-4 focus:ring-emerald-500/30"
        aria-label={open ? "Close Nova assistant" : "Open Nova assistant"}
      >
        {open ? <X size={22} /> : <MessageCircle size={22} />}
      </button>
    </div>
  );
}
