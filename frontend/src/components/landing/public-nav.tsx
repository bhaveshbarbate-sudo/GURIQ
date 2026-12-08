"use client";

import { GuriqLogo } from "@/components/brand";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import Link from "next/link";

const links = [
  { href: "#", label: "Home" },
  { href: "#product", label: "Features" },
  { href: "#how-it-works", label: "How It Works" },
  { href: "#nova", label: "About" },
];

export function PublicNav() {
  return (
    <header className="absolute inset-x-0 top-0 z-50">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link href="/" aria-label="GURIQ home">
          <GuriqLogo onDark />
        </Link>

        <nav className="hidden items-center gap-1 md:flex" aria-label="Primary">
          {links.map((link) => (
            <Link
              key={link.label}
              href={link.href}
              className="rounded-lg px-3 py-2 text-sm font-medium text-white/70 transition-colors hover:text-white"
            >
              {link.label}
            </Link>
          ))}
        </nav>

        <div className="flex items-center gap-3">
          <Link
            href="/login"
            className="hidden rounded-xl px-4 py-2 text-sm font-medium text-white/70 transition-colors hover:text-white sm:block"
          >
            Sign In
          </Link>
          <Link href="/signup">
            <Button size="sm" className="bg-emerald text-white ring-1 ring-emerald/40 hover:bg-emerald-hover">
              Get Started <span aria-hidden="true">→</span>
            </Button>
          </Link>
        </div>
      </div>
    </header>
  );
}
