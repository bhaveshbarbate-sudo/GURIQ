"use client";

import { Compass, Map, Target, TrendingUp, ArrowRight } from "lucide-react";
import { Reveal } from "./reveal";

const steps = [
  {
    n: "1",
    icon: Compass,
    title: "Discover",
    desc: "Understand your current situation.",
  },
  {
    n: "2",
    icon: Map,
    title: "Plan",
    desc: "Get a personalized roadmap.",
  },
  {
    n: "3",
    icon: Target,
    title: "Act",
    desc: "Complete missions and learn.",
  },
  {
    n: "4",
    icon: TrendingUp,
    title: "Grow",
    desc: "Track progress and reach your goals.",
  },
];

export function HowItWorks() {
  return (
    <section id="how-it-works" className="relative px-4 py-16 sm:px-6 lg:py-24">
      {/* Full how-it-works illustration from reference */}
      <div className="absolute inset-0">
        <img
          src="/assets/landing/how-it-works.png"
          alt="How it works section illustration"
          className="w-full h-full object-cover"
        />
      </div>

      {/* Overlay gradient */}
      <div
        className="absolute inset-0"
        style={{
          background:
            "linear-gradient(180deg, rgba(255,255,255,0.95) 0%, rgba(255,255,255,0.8) 50%, rgba(255,255,255,0.95) 100%)",
        }}
        aria-hidden="true"
      />

      {/* Content */}
      <div className="relative mx-auto max-w-5xl px-4 sm:px-6 lg:px-8">
        <Reveal className="mx-auto max-w-2xl text-center">
          <p className="text-xs font-semibold uppercase tracking-[0.22em] text-emerald-700">
            How It Works
          </p>
          <h2 className="mt-3 text-balance font-display text-3xl font-bold tracking-tight text-deep-forest sm:text-4xl">
            A simple cycle. A powerful journey.
          </h2>
        </Reveal>

        <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-4 lg:gap-3">
          {steps.map((s, i) => (
            <Reveal key={s.title} delay={i * 0.07}>
              <div className="relative flex flex-col items-center rounded-2xl border border-slate-200/70 bg-white p-5 text-center shadow-sm">
                <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-emerald/10 text-emerald-700">
                  <s.icon size={22} strokeWidth={2} />
                </span>
                <span className="mt-3 text-xs font-bold tracking-widest text-slate-400">
                  {s.n}
                </span>
                <h3 className="mt-1 font-display text-base font-semibold text-deep-forest">
                  {s.title}
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-500">{s.desc}</p>
                {i < steps.length - 1 && (
                  <ArrowRight
                    size={16}
                    className="absolute -right-3 top-1/2 hidden -translate-y-1/2 text-slate-300 lg:block"
                    aria-hidden="true"
                  />
                )}
              </div>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}