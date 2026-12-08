"use client";

import { cn } from "@/lib/utils";

interface GrowthScoreRingProps {
  score: number;
  size?: "sm" | "md" | "lg";
  className?: string;
  children?: React.ReactNode;
}

const sizes = {
  sm: { svg: 80, stroke: 6, text: "text-xl", radius: 34 },
  md: { svg: 120, stroke: 8, text: "text-3xl", radius: 54 },
  lg: { svg: 160, stroke: 10, text: "text-5xl", radius: 70 },
}

/**
 * Reusable growth-score progress ring.
 * Used on Dashboard and Progress pages for consistent visual identity.
 * Uses the approved Emerald #087A63 accent via the `guriq` Tailwind token.
 */
export function GrowthScoreRing({ score, size = "md", className, children }: GrowthScoreRingProps) {
  const s = sizes[size]
  const circumference = 2 * Math.PI * s.radius
  const clamped = Math.max(0, Math.min(100, score))
  const dashOffset = circumference - (clamped / 100) * circumference

  return (
    <div className={cn("relative flex shrink-0 items-center justify-center", className)}>
      <svg
        viewBox={`0 0 ${s.svg} ${s.svg}`}
        className="absolute inset-0 h-full w-full -rotate-90"
        aria-hidden
      >
        <circle
          cx={s.svg / 2}
          cy={s.svg / 2}
          r={s.radius}
          fill="none"
          stroke="var(--color-border)"
          strokeWidth={s.stroke}
        />
        <circle
          cx={s.svg / 2}
          cy={s.svg / 2}
          r={s.radius}
          fill="none"
          stroke="var(--color-primary)"
          strokeWidth={s.stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
          style={{ transition: "stroke-dashoffset 700ms ease-out" }}
        />
      </svg>
      <div className="relative text-center">
        <p className={cn("font-display font-bold tracking-tight text-slate-900", s.text)}>
          {Math.round(clamped)}
        </p>
        {children}
      </div>
    </div>
  )
}