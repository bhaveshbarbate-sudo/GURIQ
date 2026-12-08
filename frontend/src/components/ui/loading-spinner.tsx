"use client";

import { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export interface LoadingSpinnerProps extends HTMLAttributes<HTMLDivElement> {
  size?: "sm" | "md" | "lg";
  label?: string;
  className?: string;
}

const sizes = {
  sm: { spinner: "h-5 w-5", label: "text-xs", gap: "gap-2" },
  md: { spinner: "h-8 w-8", label: "text-sm", gap: "gap-3" },
  lg: { spinner: "h-12 w-12", label: "text-base", gap: "gap-4" },
};

export function LoadingSpinner({ size = "md", label, className, ...props }: LoadingSpinnerProps) {
  const s = sizes[size];

  return (
    <div
      className={cn("flex flex-col items-center justify-center", s.gap, className)}
      {...props}
      role="status"
      aria-live="polite"
    >
      <svg
        className={cn("animate-spin text-primary", s.spinner)}
        xmlns="http://www.w3.org/2000/svg"
        fill="none"
        viewBox="0 0 24 24"
        aria-hidden="true"
      >
        <circle
          className="opacity-25"
          cx="12"
          cy="12"
          r="10"
          stroke="currentColor"
          strokeWidth="3"
        />
        <path
          className="opacity-75"
          fill="currentColor"
          d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
        />
      </svg>
      {label && <p className={cn("font-medium text-secondary", s.label)}>{label}</p>}
    </div>
  );
}

export function InlineLoadingSpinner({ size = "sm", className }: { size?: "sm" | "md"; className?: string }) {
  const s = sizes[size];
  return (
    <svg
      className={cn("animate-spin text-primary", s.spinner, className)}
      xmlns="http://www.w3.org/2000/svg"
      fill="none"
      viewBox="0 0 24 24"
      aria-hidden="true"
    >
      <circle
        className="opacity-25"
        cx="12"
        cy="12"
        r="10"
        stroke="currentColor"
        strokeWidth="3"
      />
      <path
        className="opacity-75"
        fill="currentColor"
        d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
      />
    </svg>
  );
}