"use client";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import { ArrowRight, Check, ChevronDown, Sparkles } from "lucide-react";
import Link from "next/link";
import { Reveal } from "./reveal";

export function Hero() {
  const { status } = useAuth();
  const authenticated = status === "authenticated";

  return (
    <section className="relative overflow-hidden px-4 pb-20 pt-32 sm:px-6 sm:pt-36 lg:pb-28">
      {/* soft gradient blobs */}
      <div aria-hidden className="pointer-events-none absolute inset-0">
        <div className="animate-float-slow absolute -top-24 right-[8%] h-72 w-72 rounded-full bg-emerald-300/25 blur-3xl sm:h-96 sm:w-96" />
        <div
          className="animate-float-slow absolute -left-24 top-40 h-64 w-64 rounded-full bg-cyan-300/20 blur-3xl sm:h-80 sm:w-80"
          style={{ animationDelay: "-5s" }}
        />
        <div className="animate-pulse-soft absolute bottom-0 left-1/2 h-56 w-[36rem] -translate-x-1/2 rounded-full bg-amber-200/25 blur-3xl" />
      </div>

      <div className="relative mx-auto grid max-w-6xl items-center gap-14 lg:grid-cols-[1.15fr_1fr]">
        <div className="text-center lg:text-left">
          <Reveal>
            <span className="inline-flex items-center gap-2 rounded-full border border-emerald-200/80 bg-white/70 px-4 py-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-700 backdrop-blur-sm">
              <Sparkles size={13} />
              AI growth platform for students
            </span>
          </Reveal>

          <Reveal delay={0.08}>
            <h1 className="mt-6 text-balance text-4xl font-bold leading-[1.08] tracking-tight text-slate-900 sm:text-5xl lg:text-[3.6rem]">
              Your goals are complicated.{" "}
              <span className="bg-gradient-to-r from-emerald-600 via-teal-600 to-cyan-600 bg-clip-text text-transparent">
                Your path doesn&rsquo;t have to be.
              </span>
            </h1>
          </Reveal>

          <Reveal delay={0.16}>
            <p className="mx-auto mt-6 max-w-xl text-base leading-relaxed text-slate-600 sm:text-lg lg:mx-0">
              GURIQ turns what you want to achieve into a clear roadmap, daily missions, and honest
              feedback — guided by Nova, your AI growth mentor.
            </p>
          </Reveal>

          <Reveal delay={0.24}>
            <div className="mt-8 flex flex-col items-center gap-3 sm:flex-row lg:justify-start sm:justify-center">
              <Link href={authenticated ? "/dashboard" : "/signup"} className="w-full sm:w-auto">
                <Button size="lg" className="w-full sm:w-auto" rightIcon={<ArrowRight size={17} />}>
                  {authenticated ? "Open Dashboard" : "Start Your Journey"}
                </Button>
              </Link>
              <a href="#product" className="w-full sm:w-auto">
                <Button
                  size="lg"
                  variant="outline"
                  className="w-full sm:w-auto"
                  rightIcon={<ChevronDown size={17} />}
                >
                  Explore GURIQ
                </Button>
              </a>
            </div>
          </Reveal>

          {!authenticated && (
            <Reveal delay={0.3}>
              <p className="mt-5 text-sm text-slate-500">
                Already have an account?{" "}
                <Link href="/login" className="font-semibold text-emerald-700 hover:underline">
                  Log in
                </Link>
              </p>
            </Reveal>
          )}
        </div>

        <Reveal delay={0.2} className="relative">
          <ProductPreview />
        </Reveal>
      </div>
    </section>
  );
}

/**
 * Illustrative product preview — a small snapshot of the GURIQ experience.
 * Decorative marketing visual only; it does not represent any real user data.
 */
function ProductPreview() {
  return (
    <div className="relative mx-auto w-full max-w-md" aria-hidden>
      <div className="glass rounded-3xl p-5 shadow-[0_24px_64px_rgba(15,23,42,0.1)] sm:p-6">
        <div className="flex items-center justify-between">
          <p className="font-display text-sm font-semibold text-slate-900">Today&rsquo;s missions</p>
          <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
            2 of 3 done
          </span>
        </div>

        <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-slate-200/80">
          <div className="h-full w-2/3 rounded-full bg-gradient-to-r from-emerald-500 to-cyan-500" />
        </div>

        <ul className="mt-4 space-y-2.5">
          <PreviewRow done title="Refine portfolio case study" minutes="45 min" />
          <PreviewRow done title="Practice behavioral answers" minutes="20 min" />
          <PreviewRow title="Draft outreach message" minutes="15 min" />
        </ul>

        <div className="mt-5 flex items-start gap-3 rounded-2xl bg-gradient-to-br from-emerald-50 to-cyan-50 p-4">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white text-emerald-600 shadow-sm">
            <Sparkles size={15} />
          </span>
          <p className="text-xs leading-relaxed text-slate-700">
            <span className="font-semibold text-emerald-800">Nova:</span> Tackle the outreach draft
            next — it takes fifteen minutes and unlocks tomorrow&rsquo;s interview mission.
          </p>
        </div>
      </div>

      <div className="glass absolute -bottom-6 -left-3 hidden rounded-2xl px-4 py-3 shadow-lg sm:block">
        <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Roadmap</p>
        <p className="mt-0.5 text-xs font-medium text-slate-800">Phase 2 · Portfolio sprint</p>
      </div>

      <div className="glass absolute -right-2 -top-5 hidden rounded-2xl px-4 py-3 shadow-lg sm:block">
        <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Evaluation</p>
        <p className="mt-0.5 text-xs font-medium text-slate-800">Strong reflection, clear next step</p>
      </div>
    </div>
  );
}

function PreviewRow({ title, minutes, done }: { title: string; minutes: string; done?: boolean }) {
  return (
    <li
      className={`flex items-center gap-3 rounded-xl border px-3.5 py-2.5 ${
        done ? "border-emerald-100 bg-emerald-50/60" : "border-slate-100 bg-white/80"
      }`}
    >
      <span
        className={`flex h-5 w-5 items-center justify-center rounded-full ${
          done ? "bg-emerald-500 text-white" : "border-2 border-slate-300 bg-white"
        }`}
      >
        {done && <Check size={12} strokeWidth={3} />}
      </span>
      <span className={`flex-1 text-xs font-medium ${done ? "text-slate-500 line-through" : "text-slate-800"}`}>
        {title}
      </span>
      <span className="text-[10px] text-slate-400">{minutes}</span>
    </li>
  );
}
