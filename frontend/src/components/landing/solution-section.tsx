"use client";

import { Button } from "@/components/ui/button";
import {
  Bot,
  Map,
  BookOpen,
  ListTodo,
  Trophy,
  RefreshCw,
  Sparkles,
  ArrowRight,
} from "lucide-react";
import Link from "next/link";
import { Reveal } from "./reveal";

const features = [
  { icon: Bot, label: "AI Companion (Nova)" },
  { icon: Map, label: "Personalized Roadmaps" },
  { icon: BookOpen, label: "Learning Library" },
  { icon: ListTodo, label: "Missions" },
  { icon: Trophy, label: "Progress & Achievements" },
  { icon: RefreshCw, label: "Weekly Reviews" },
];

export function SolutionSection() {
  return (
    <section id="solution" className="relative px-4 py-16 sm:px-6 lg:py-24">
      {/* Full solution illustration from reference */}
      <div className="absolute inset-0">
        <img
          src="/assets/landing/solution.png"
          alt="Solution section illustration"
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
        <div className="mx-auto grid max-w-5xl items-center gap-10 lg:grid-cols-[1fr_1.15fr]">
          {/* Left: content */}
          <div className="order-1 text-center lg:order-2 lg:text-left">
            <Reveal>
              <p className="text-xs font-semibold uppercase tracking-[0.22em] text-emerald-700">
                The Guriq Solution
              </p>
            </Reveal>
            <Reveal delay={0.06}>
              <h2 className="mt-3 text-balance font-display text-3xl font-bold tracking-tight text-deep-forest sm:text-4xl">
                Your complete growth system.
              </h2>
              <p className="mx-auto mt-3 max-w-md text-base leading-relaxed text-slate-600 lg:mx-0">
                GURIQ combines AI guidance, structured roadmaps, and actionable
                missions — all in one place.
              </p>
            </Reveal>

            <Reveal delay={0.12}>
              <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3">
                {features.map((f) => (
                  <div
                    key={f.label}
                    className="flex items-center gap-2.5 rounded-xl border border-slate-200/70 bg-slate-50/60 px-3 py-3 text-left"
                  >
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-emerald/10 text-emerald-700">
                      <f.icon size={16} strokeWidth={2} />
                    </span>
                    <span className="text-xs font-medium leading-tight text-slate-700">{f.label}</span>
                  </div>
                ))}
              </div>
            </Reveal>

            <Reveal delay={0.18}>
              <Link href="#product" className="mt-7 inline-flex">
                <Button leftIcon={<Sparkles size={16} />}>
                  Discover GURIQ
                  <ArrowRight size={15} />
                </Button>
              </Link>
            </Reveal>
          </div>

          {/* Right: illustration from reference */}
          <Reveal className="relative order-2 lg:order-1">
            <div className="aspect-[4/3] w-full max-w-lg mx-auto lg:mx-0">
              <div className="absolute inset-0 bg-gradient-to-r from-transparent via-emerald/10 to-emerald/20" aria-hidden="true" />
            </div>
          </Reveal>
        </div>
      </div>
    </section>
  );
}