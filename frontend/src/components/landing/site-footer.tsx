import { GuriqLogo } from "@/components/brand";
import Link from "next/link";

export function SiteFooter() {
  return (
    <footer className="bg-forest-green px-4 py-12 sm:px-6 lg:py-16">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-8 sm:flex-row sm:items-start">
        <div className="text-center sm:text-left">
          <GuriqLogo showTagline onDark />
          <p className="mt-4 max-w-xs text-sm leading-relaxed text-white/70">
            Quiet Momentum. Lasting Change.
          </p>
        </div>

        <nav className="grid grid-cols-2 gap-x-14 gap-y-2 text-sm" aria-label="Footer">
          <Link href="#product" className="text-white/70 transition-colors hover:text-white">
            Product
          </Link>
          <Link href="/login" className="text-white/70 transition-colors hover:text-white">
            Log in
          </Link>
          <Link href="#how-it-works" className="text-white/70 transition-colors hover:text-white">
            How it works
          </Link>
          <Link href="/signup" className="text-white/70 transition-colors hover:text-white">
            Sign up
          </Link>
          <Link href="#nova" className="text-white/70 transition-colors hover:text-white">
            Nova
          </Link>
        </nav>
      </div>

      <div className="mx-auto mt-10 flex max-w-6xl flex-col items-center justify-between gap-3 border-t border-white/10 pt-6 text-xs text-white/50 sm:flex-row">
        <p>© {new Date().getFullYear()} GURIQ. Built with discipline.</p>
        <p>AI mentoring — honest guidance, no exaggerated promises.</p>
      </div>
    </footer>
  );
}