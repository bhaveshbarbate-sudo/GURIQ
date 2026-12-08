"use client";

import { HTMLAttributes, createElement, ElementType } from "react";
import { Button } from "./button";
import { cn } from "@/lib/utils";

export interface EmptyStateProps extends HTMLAttributes<HTMLDivElement> {
  icon?: ElementType;
  title: string;
  description?: string;
  actionLabel?: string;
  onAction?: () => void;
  actionHref?: string;
  variant?: "default" | "feature" | "content";
  className?: string;
}

export function EmptyState({
  icon,
  title,
  description,
  actionLabel,
  onAction,
  actionHref,
  variant = "default",
  className,
  ...props
}: EmptyStateProps) {
  const variants = {
    default: "card text-center py-10 px-6",
    feature: "card text-center py-12 px-8",
    content: "card text-center py-12 px-8 border-dashed",
  };

  return (
    <div
      className={cn(variants[variant], className)}
      {...props}
    >
      {icon && (
        <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-muted text-secondary">
          {createElement(icon, { size: 28 })}
        </div>
      )}
      <h3 className="text-lg font-semibold text-primary">{title}</h3>
      {description && (
        <p className="mt-2 max-w-sm mx-auto text-sm text-secondary">{description}</p>
      )}
      {(actionLabel && (onAction || actionHref)) && (
        <div className="mt-6">
          {actionHref ? (
            <a
              href={actionHref}
              className="inline-flex items-center gap-2 btn btn-primary btn-md"
            >
              {actionLabel}
            </a>
          ) : (
            <Button
              variant="primary"
              onClick={onAction}
            >
              {actionLabel}
            </Button>
          )}
        </div>
      )}
    </div>
  );
}