"use client";

import { cn } from "@/lib/utils";

interface PhaseBadgeProps {
  status: "completed" | "in_progress" | "not_started" | string;
  className?: string;
}

const variantClasses = {
  completed: "bg-emerald-100 text-emerald-800 border-emerald-200",
  in_progress: "bg-emerald-100 text-emerald-800 border-emerald-200",
  not_started: "bg-slate-100 text-slate-600 border-slate-200",
}

export function PhaseBadge({ status, className }: PhaseBadgeProps) {
  const variant = variantClasses[status as keyof typeof variantClasses] ?? variantClasses.not_started

  return (
    <span className={cn(
      "inline-flex items-center px-2.5 py-0.5 text-xs font-medium rounded-full border",
      variant,
      className
    )}>
      {status?.replace("_", " ") || "Not started"}
    </span>
  )
}