"use client";

import { Check } from "lucide-react";
import { Reveal } from "./reveal";

const bullets = [
  "Not sure what career or skill to pursue",
  "Have goals but no clear plan",
  "Struggle with consistency and motivation",
];

export function ChallengeSection() {
  return (
    <section id="challenge" className="relative px-4 py-16 sm:px-6 lg:py-24">
      {/* Full challenge illustration from reference */}
      <div className="absolute inset-0">
        <img
          src="/assets/landing/challenge.png"
          alt="Challenge section illustration"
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
        <div className="text-center lg:text-left">
          <Reveal>
            <p className="text-xs font-semibold uppercase tracking-[0.22em] text-emerald-700">
              The Challenge
            </p>
          </Reveal>
          <Reveal delay={0.06}>
            <h2 className="mt-3 text-balance font-display text-3xl font-bold tracking-tight text-deep-forest sm:text-4xl">
              Feeling lost?
            </h2>
            <p className="mx-auto mt-3 max-w-md text-base leading-relaxed text-slate-600 lg:mx-0">
              You&apos;re not alone. Many young people feel confused,
              overwhelmed, or stuck at some point.
            </p>
          </Reveal>
          <Reveal delay={0.12}>
            <ul className="mx-auto mt-6 max-w-md space-y-3 lg:mx-0">
              {bullets.map((b) => (
                <li key={b} className="flex items-start gap-3">
                  <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald/10 text-emerald-700">
                    <Check size={13} strokeWidth={3} />
                  </span>
                  <span className="text-sm text-slate-700">{b}</span>
                </li>
              ))}
            </ul>
          </Reveal>
        </div>
      </div>
    </section>
  );
}