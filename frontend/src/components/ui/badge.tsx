"use client";

import { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: "default" | "primary" | "success" | "warning" | "danger" | "outline" | "neutral" | "emerald" | "amber" | "blue" | "orange" | "slate";
  children: ReactNode;
}

export function Badge({ variant = "default", className, children, ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        "badge",
        `badge-${variant}`,
        className
      )}
      {...props}
    >
      {children}
    </span>
  );
}