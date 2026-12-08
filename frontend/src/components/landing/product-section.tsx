"use client";

import { Compass, ListTodo, BookOpen, BarChart3, RefreshCw } from "lucide-react";
import { Reveal } from "./reveal";

const features = [
  { icon: Compass, title: "Roadmaps", desc: "Personalized paths to your goals." },
  { icon: ListTodo, title: "Missions", desc: "Turn learning into action." },
  { icon: BookOpen, title: "Library", desc: "Lessons, resources, and exercises." },
  { icon: BarChart3, title: "Progress", desc: "Track your growth and achievements." },
  { icon: RefreshCw, title: "Weekly Reviews", desc: "Reflect, adjust, move forward." },
];

export function ProductSection() {
  return (
    <section id="product" className="relative px-4 py-16 sm:px-6 lg:py-24">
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
      <div className="relative mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <Reveal className="mx-auto max-w-2xl text-center">
          <p className="text-xs font-semibold uppercase tracking-[0.22em] text-emerald-700">
            Powerful Features
          </p>
          <h2 className="mt-3 text-balance font-display text-3xl font-bold tracking-tight text-deep-forest sm:text-4xl">
            Everything you need to grow — in one place.
          </h2>
        </Reveal>

        <div className="mt-12 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
          {features.map((f, i) => (
            <Reveal key={f.title} delay={i * 0.05}>
              <div className="flex flex-col items-center rounded-2xl border border-slate-200/70 bg-slate-50/50 p-5 text-center transition-all duration-300 hover:-translate-y-1 hover:bg-white hover:shadow-md">
                <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-emerald/10 text-emerald-700">
                  <f.icon size={22} strokeWidth={2} />
                </span>
                <h3 className="mt-4 font-display text-sm font-semibold text-deep-forest">
                  {f.title}
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-500">{f.desc}</p>
              </div>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}