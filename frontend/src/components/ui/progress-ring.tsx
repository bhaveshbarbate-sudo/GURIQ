"use client";

import { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export interface ProgressRingProps extends HTMLAttributes<HTMLDivElement> {
  value: number;
  max?: number;
  size?: "sm" | "md" | "lg" | "xl";
  strokeWidth?: number;
  showValue?: boolean;
  label?: string;
  className?: string;
}

const sizes = {
  sm: { dimension: 48, stroke: 4, radius: 20, textSize: "text-xs" },
  md: { dimension: 72, stroke: 6, radius: 30, textSize: "text-sm" },
  lg: { dimension: 120, stroke: 8, radius: 52, textSize: "text-2xl" },
  xl: { dimension: 160, stroke: 10, radius: 70, textSize: "text-4xl" },
};

export function ProgressRing({
  value,
  max = 100,
  size = "md",
  strokeWidth,
  showValue = true,
  label,
  className,
  ...props
}: ProgressRingProps) {
  const s = sizes[size];
  const stroke = strokeWidth || s.stroke;
  const radius = s.radius;
  const circumference = 2 * Math.PI * radius;
  const clamped = Math.max(0, Math.min(100, (value / max) * 100));
  const dashOffset = circumference - (clamped / 100) * circumference;

  return (
    <div
      className={cn("relative inline-flex flex-col items-center justify-center", className)}
      {...props}
    >
      <div className="relative flex items-center justify-center" style={{ width: s.dimension, height: s.dimension }}>
        <svg
          className="progress-ring"
          viewBox={`0 0 ${s.dimension} ${s.dimension}`}
          aria-hidden="true"
        >
          <circle
            className="progress-ring-bg"
            cx={s.dimension / 2}
            cy={s.dimension / 2}
            r={radius}
            strokeWidth={stroke}
          />
          <circle
            className="progress-ring-fg"
            cx={s.dimension / 2}
            cy={s.dimension / 2}
            r={radius}
            strokeWidth={stroke}
            strokeDasharray={circumference}
            strokeDashoffset={dashOffset}
          />
        </svg>
        {showValue && (
          <div className="absolute inset-0 flex items-center justify-center">
            <span className={cn("font-display font-bold text-primary", s.textSize)}>
              {Math.round(clamped)}%
            </span>
          </div>
        )}
      </div>
      {label && (
        <p className="mt-2 text-sm text-secondary text-center">{label}</p>
      )}
    </div>
  );
}