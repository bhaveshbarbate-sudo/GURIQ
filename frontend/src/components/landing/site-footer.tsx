import { GuriqLogo } from "@/components/brand";
import Link from "next/link";

export function SiteFooter() {
  return (
    <footer className="border-t border-sand-200/70 bg-sand-100/60 px-4 py-12 sm:px-6">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-8 sm:flex-row sm:items-start">
        <div>
          <GuriqLogo />
          <p className="mt-3 max-w-xs text-sm leading-relaxed text-slate-500">
            No matter where you are — GURIQ knows the way. An AI growth companion for students and
            young builders.
          </p>
        </div>

        <nav className="grid grid-cols-2 gap-x-14 gap-y-2 text-sm" aria-label="Footer">
          <Link href="#product" className="text-slate-600 transition-colors hover:text-slate-900">
            Product
          </Link>
          <Link href="/login" className="text-slate-600 transition-colors hover:text-slate-900">
            Log in
          </Link>
          <Link href="#how-it-works" className="text-slate-600 transition-colors hover:text-slate-900">
            How it works
          </Link>
          <Link href="/signup" className="text-slate-600 transition-colors hover:text-slate-900">
            Sign up
          </Link>
          <Link href="#nova" className="text-slate-600 transition-colors hover:text-slate-900">
            Nova
          </Link>
        </nav>
      </div>

      <div className="mx-auto mt-10 flex max-w-6xl flex-col items-center justify-between gap-3 border-t border-sand-200/70 pt-6 text-xs text-slate-400 sm:flex-row">
        <p>© {new Date().getFullYear()} GURIQ. Built with discipline.</p>
        <p>AI mentoring — honest guidance, no exaggerated promises.</p>
      </div>
    </footer>
  );
}
