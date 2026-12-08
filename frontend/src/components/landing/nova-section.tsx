"use client";

import { Button } from "@/components/ui/button";
import { CheckCircle2, MessageCircle } from "lucide-react";
import Link from "next/link";
import { Reveal } from "./reveal";

const traits = [
  "Get personalized advice",
  "Break down big goals",
  "Stay motivated",
  "Never feel alone",
];

export function NovaSection() {
  return (
    <section id="nova" className="relative px-4 py-16 sm:px-6 lg:py-24">
      {/* Full nova illustration from reference */}
      <div className="absolute inset-0">
        <img
          src="/assets/landing/how-it-works.png"
          alt="Nova section illustration"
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
                Meet Nova
              </p>
            </Reveal>
            <Reveal delay={0.06}>
              <h2 className="mt-3 text-balance font-display text-3xl font-bold tracking-tight text-deep-forest sm:text-4xl">
                Your AI Growth Partner
              </h2>
              <p className="mx-auto mt-3 max-w-md text-base leading-relaxed text-slate-600 lg:mx-0">
                Nova understands your goals, asks the right questions, and helps
                you stay on track — every step of the way.
              </p>
            </Reveal>

            <Reveal delay={0.12}>
              <ul className="mx-auto mt-6 max-w-md space-y-2.5 lg:mx-0">
                {traits.map((t) => (
                  <li key={t} className="flex items-center gap-3">
                    <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald/10 text-emerald-700">
                      <CheckCircle2 size={15} />
                    </span>
                    <span className="text-sm text-slate-700">{t}</span>
                  </li>
                ))}
              </ul>
            </Reveal>

            <Reveal delay={0.18}>
              <Link href="/nova" className="mt-7 inline-flex">
                <Button leftIcon={<MessageCircle size={16} />}>Chat with Nova</Button>
              </Link>
            </Reveal>
          </div>

          {/* Right: illustration placeholder */}
          <Reveal className="relative order-2 lg:order-1">
            <div className="aspect-[4/3.4] w-full max-w-lg mx-auto lg:mx-0">
              <div className="absolute inset-0 bg-gradient-to-r from-transparent via-emerald/10 to-emerald/20" aria-hidden="true" />
            </div>
          </Reveal>
        </div>
      </div>
    </section>
  );
}