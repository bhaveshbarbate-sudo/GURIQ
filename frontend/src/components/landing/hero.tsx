"use client";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import { ArrowRight, Play, Compass, Map, Flag, TrendingUp } from "lucide-react";
import Link from "next/link";
import { Reveal } from "./reveal";


export function Hero() {
  const { status } = useAuth();
  const authenticated = status === "authenticated";

  return (
    <section className="relative overflow-hidden bg-forest-green px-4 pb-16 pt-28 sm:px-6 lg:pb-24">
      {/* Full hero illustration from reference */}
      <div className="absolute inset-0">
        <img
          src="/assets/landing/hero.png"
          alt="Cinematic fantasy landscape — an elf guide among mountains and a glowing crystal spire"
          className="w-full h-full object-cover"
        />
      </div>

      {/* Dark overlay gradient matching reference */}
      <div
        className="absolute inset-0"
        style={{
          background:
            "linear-gradient(180deg, rgba(20,33,26,0.85) 0%, rgba(20,33,26,0.6) 40%, rgba(20,33,26,0.9) 100%)",
        }}
        aria-hidden="true"
      />

      {/* Content overlay - two column layout */}
      <div className="relative mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-20 lg:py-28">
        <div className="grid gap-10 lg:grid-cols-[1.1fr_1fr] items-start">
          {/* Left: copy + actions */}
          <div className="text-center lg:text-left z-10">
            <Reveal>
              <p className="text-xs font-semibold uppercase tracking-[0.22em] text-emerald-300">
                Your Personal Growth Operating System —
              </p>
            </Reveal>
            <Reveal delay={0.06}>
              <h1 className="mt-4 text-balance font-display text-4xl font-bold leading-[1.05] tracking-tight text-white sm:text-5xl lg:text-[3.4rem]">
                No matter where you are —{" "}
                <span className="text-emerald-400">GURIQ knows the way.</span>
              </h1>
            </Reveal>
            <Reveal delay={0.12}>
              <p className="mx-auto mt-5 max-w-lg text-base leading-relaxed text-white/70 sm:text-lg lg:mx-0">
                Turn your dreams into a clear plan, build real skills, and make
                measurable progress — with the power of AI.
              </p>
            </Reveal>
            <Reveal delay={0.18}>
              <div className="mt-7 flex flex-col items-center gap-3 sm:flex-row lg:justify-start sm:justify-center">
                <Link
                  href={authenticated ? "/dashboard" : "/signup"}
                  className="w-full sm:w-auto"
                >
                  <Button size="lg" className="w-full sm:w-auto" rightIcon={<ArrowRight size={17} />}>
                    {authenticated ? "Open Dashboard" : "Get Started Free"}
                  </Button>
                </Link>
                <Link href="#product" className="w-full sm:w-auto">
                  <Button
                    size="lg"
                    variant="outline"
                    className="w-full sm:w-auto bg-white/5 text-white ring-1 ring-white/25 hover:bg-white/10"
                  >
                    <span className="flex h-7 w-7 items-center justify-center rounded-full bg-white/15">
                      <Play size={13} />
                    </span>
                    Watch Intro
                  </Button>
                </Link>
              </div>
            </Reveal>
            <Reveal delay={0.24}>
              <div className="mt-7 flex flex-wrap items-center justify-center gap-2 lg:justify-start">
                {chips.map((c) => (
                  <span
                    key={c.label}
                    className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/5 px-3 py-1.5 text-xs font-medium text-white/80"
                  >
                    <c.icon size={13} className="text-emerald-300" />
                    {c.label}
                  </span>
                ))}
              </div>
            </Reveal>
          </div>

          {/* Right: character illustration is now part of the hero image */}
          <Reveal delay={0.14} className="hidden lg:block relative">
            <div className="aspect-[4/3] w-full max-w-md mx-auto lg:mx-0">
              {/* The character is embedded in the hero image, this is a placeholder for any additional overlay */}
              <div className="absolute inset-0 bg-gradient-to-l from-transparent via-forest-green/20 to-forest-green/40" aria-hidden="true" />
            </div>
          </Reveal>
        </div>
      </div>
    </section>
  );
}

const chips = [
  { icon: Compass, label: "Find Your Direction" },
  { icon: Map, label: "Build Your Plan" },
  { icon: Flag, label: "Take Action" },
  { icon: TrendingUp, label: "Grow & Thrive" },
];