"use client";

import { Bot, CheckCircle2, ShieldCheck, Sparkles } from "lucide-react";
import { Reveal } from "./reveal";

const traits = [
  "Wise and honest, like an older sibling",
  "Strategic but friendly — never judgmental",
  "Disciplined, so you stay on track",
];

export function NovaSection() {
  return (
    <section id="nova" className="scroll-mt-24 px-4 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-2">
        <Reveal>
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-emerald-700">
            Meet Nova
          </p>
          <h2 className="mt-3 text-balance text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            Your AI growth mentor, inside every step.
          </h2>
          <p className="mt-4 text-base leading-relaxed text-slate-600">
            Nova is the intelligence at the heart of GURIQ. Nova helps you get clear on what
            matters, builds your plan, checks in on your execution, and gives you grounded
            feedback — without the fluff.
          </p>
          <ul className="mt-6 space-y-3">
            {traits.map((trait) => (
              <li key={trait} className="flex items-start gap-3 text-sm text-slate-700">
                <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-emerald-600" />
                {trait}
              </li>
            ))}
          </ul>
          <div className="mt-7 inline-flex items-center gap-2 rounded-full border border-cyan-200/80 bg-white/70 px-4 py-2 text-xs font-medium text-slate-600 backdrop-blur-sm">
            <ShieldCheck size={14} className="text-cyan-600" />
            Honest guidance — no exaggerated promises.
          </div>
        </Reveal>

        <Reveal delay={0.15}>
          <div className="glass mx-auto max-w-md rounded-3xl p-5 shadow-[0_24px_64px_rgba(15,23,42,0.08)] sm:p-6" aria-hidden>
            <div className="mb-4 flex items-center gap-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500 to-cyan-500 text-white shadow-sm">
                <Bot size={20} />
              </span>
              <div>
                <p className="font-display text-sm font-semibold text-slate-900">Nova</p>
                <p className="text-xs text-slate-500">AI growth mentor</p>
              </div>
              <span className="ml-auto inline-flex items-center gap-1.5 text-[11px] font-medium text-emerald-700">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                Online
              </span>
            </div>

            <div className="space-y-3">
              <div className="max-w-[85%] rounded-2xl rounded-bl-md bg-slate-100 px-4 py-3 text-sm leading-relaxed text-slate-800">
                I reviewed your reflection from yesterday. Your consistency is improving — let&rsquo;s
                protect the morning focus block this week.
              </div>
              <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-emerald-600 px-4 py-3 text-sm leading-relaxed text-white">
                What should I focus on tomorrow?
              </div>
              <div className="max-w-[85%] rounded-2xl rounded-bl-md bg-slate-100 px-4 py-3 text-sm leading-relaxed text-slate-800">
                One deep-work mission on your portfolio case study, then a short reflection. Small,
                honest steps — that is how you compound.
              </div>
            </div>

            <div className="mt-4 flex items-center gap-2 rounded-xl border border-slate-200/80 bg-white/70 px-3.5 py-2.5">
              <Sparkles size={14} className="text-emerald-500" />
              <span className="text-xs text-slate-400">Ask Nova anything…</span>
              <span className="ml-auto h-4 w-px animate-pulse bg-slate-300" />
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
