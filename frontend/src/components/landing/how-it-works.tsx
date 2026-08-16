"use client";

import { Compass, ListChecks, PenLine, Route, TrendingUp } from "lucide-react";
import { Reveal } from "./reveal";

const steps = [
  {
    number: "01",
    title: "Discover",
    description: "Understand your goals and where you are starting from.",
    icon: Compass,
    tint: "bg-emerald-100 text-emerald-700",
  },
  {
    number: "02",
    title: "Plan",
    description: "Nova creates a personalized roadmap built around you.",
    icon: Route,
    tint: "bg-teal-100 text-teal-700",
  },
  {
    number: "03",
    title: "Act",
    description: "Turn the roadmap into small, daily missions.",
    icon: ListChecks,
    tint: "bg-cyan-100 text-cyan-700",
  },
  {
    number: "04",
    title: "Reflect",
    description: "Learn from what you actually did, not what you planned.",
    icon: PenLine,
    tint: "bg-amber-100 text-amber-700",
  },
  {
    number: "05",
    title: "Grow",
    description: "Track your progress and keep improving week after week.",
    icon: TrendingUp,
    tint: "bg-emerald-100 text-emerald-700",
  },
];

export function HowItWorks() {
  return (
    <section id="how-it-works" className="scroll-mt-24 px-4 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto max-w-6xl">
        <Reveal className="mx-auto max-w-2xl text-center">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-emerald-700">
            How GURIQ works
          </p>
          <h2 className="mt-3 text-balance text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            A simple loop, repeated with discipline.
          </h2>
          <p className="mt-4 text-base leading-relaxed text-slate-600">
            Growth is not one big leap. It is a steady rhythm of clarity, action, and honest
            reflection — every day.
          </p>
        </Reveal>

        <div className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-5 lg:gap-3">
          {steps.map((step, index) => (
            <Reveal key={step.title} delay={index * 0.08}>
              <article className="glass group h-full rounded-2xl p-5 transition-transform duration-300 hover:-translate-y-1">
                <div className="flex items-center justify-between">
                  <span
                    className={`flex h-10 w-10 items-center justify-center rounded-xl ${step.tint}`}
                  >
                    <step.icon size={19} strokeWidth={2} />
                  </span>
                  <span className="font-display text-xs font-bold text-slate-300">{step.number}</span>
                </div>
                <h3 className="mt-4 font-display text-base font-semibold text-slate-900">
                  {step.title}
                </h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{step.description}</p>
              </article>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}
