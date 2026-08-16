"use client";

import {
  BarChart3,
  Compass,
  ListTodo,
  Map,
  MessageCircle,
  PenLine,
  Star,
} from "lucide-react";
import { Reveal } from "./reveal";

const features = [
  {
    icon: Compass,
    title: "Clarity first",
    description: "Discover what you actually want to achieve — not what others expect from you.",
  },
  {
    icon: Map,
    title: "Personal roadmap",
    description: "A sequenced plan with phases and milestones, built around your starting point.",
  },
  {
    icon: ListTodo,
    title: "Daily missions",
    description: "Small, concrete actions every day that move the roadmap forward.",
  },
  {
    icon: PenLine,
    title: "Guided reflection",
    description: "Capture what worked and what felt hard, right after each mission.",
  },
  {
    icon: Star,
    title: "AI evaluation",
    description: "Honest feedback on your work: strengths, gaps, and the next best step.",
  },
  {
    icon: BarChart3,
    title: "Progress you can see",
    description: "Track completion and momentum so the path always stays visible.",
  },
];

export function ProductSection() {
  return (
    <section id="product" className="scroll-mt-24 px-4 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto max-w-6xl">
        <div className="grid items-end gap-8 lg:grid-cols-[1.2fr_1fr]">
          <Reveal>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-emerald-700">
              What GURIQ does
            </p>
            <h2 className="mt-3 text-balance text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
              No matter where you are — GURIQ knows the way.
            </h2>
          </Reveal>
          <Reveal delay={0.1}>
            <p className="text-base leading-relaxed text-slate-600 lg:pb-1">
              GURIQ is an AI-powered personal growth platform for students and young people. One
              calm place to plan, act, reflect, and grow — with your mentor alongside.
            </p>
          </Reveal>
        </div>

        <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {features.map((feature, index) => (
            <Reveal key={feature.title} delay={(index % 3) * 0.08}>
              <article className="glass group h-full rounded-2xl p-6 transition-all duration-300 hover:-translate-y-1 hover:shadow-[0_20px_48px_rgba(15,23,42,0.08)]">
                <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-50 to-cyan-50 text-emerald-600 ring-1 ring-emerald-100">
                  <feature.icon size={20} strokeWidth={2} />
                </span>
                <h3 className="mt-4 font-display text-base font-semibold text-slate-900">
                  {feature.title}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{feature.description}</p>
              </article>
            </Reveal>
          ))}
        </div>

        <Reveal delay={0.1} className="mt-10">
          <div className="glass mx-auto flex max-w-2xl items-center justify-center gap-3 rounded-2xl px-6 py-4 text-center">
            <MessageCircle size={17} className="shrink-0 text-emerald-600" />
            <p className="text-sm text-slate-600">
              Prefer conversation? <span className="font-semibold text-slate-900">Nova is always a
              message away</span> — on the dashboard or the floating assistant.
            </p>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
