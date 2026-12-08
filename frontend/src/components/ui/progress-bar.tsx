"use client";

import { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export interface ProgressBarProps extends HTMLAttributes<HTMLDivElement> {
  value: number;
  max?: number;
  size?: "sm" | "md" | "lg";
  color?: "primary" | "success" | "warning" | "danger" | "emerald";
  showPercentage?: boolean;
  label?: string;
  className?: string;
}

const heights = {
  sm: "h-1.5",
  md: "h-2.5",
  lg: "h-3.5",  // 14px - matches reference better
};

const colors = {
  primary: "bg-primary",
  success: "bg-success",
  warning: "bg-warning",
  danger: "bg-danger",
  emerald: "bg-emerald-600",
};

export function ProgressBar({
  value,
  max = 100,
  size = "md",
  color = "primary",
  showPercentage = false,
  label,
  className,
  ...props
}: ProgressBarProps) {
  const clamped = Math.max(0, Math.min(100, (value / max) * 100));

  return (
    <div className={cn("w-full", className)} {...props}>
      {(label || showPercentage) && (
        <div className="flex items-center justify-between mb-1.5">
          {label && <span className="text-sm font-medium text-primary">{label}</span>}
          {showPercentage && (
            <span className="text-sm font-mono tabular-nums text-secondary">
              {Math.round(clamped)}%
            </span>
          )}
        </div>
      )}
      <div
        className={cn(
          "relative overflow-hidden rounded-full bg-muted",
          heights[size]
        )}
        role="progressbar"
        aria-valuenow={Math.round(clamped)}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={label || "Progress"}
      >
        <div
          className={cn(
            "h-full rounded-full transition-all duration-500 ease-out",
            colors[color]
          )}
          style={{ width: `${clamped}%` }}
        />
      </div>
    </div>
  );
}