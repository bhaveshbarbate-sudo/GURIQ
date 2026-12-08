"use client";

import { HTMLAttributes, ReactNode } from "react";
import { Button } from "./button";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { cn } from "@/lib/utils";

export interface ErrorStateProps extends HTMLAttributes<HTMLDivElement> {
  title: string;
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
  icon?: ReactNode;
  className?: string;
}

export function ErrorState({
  title,
  message,
  onRetry,
  retryLabel = "Try again",
  icon,
  className,
  ...props
}: ErrorStateProps) {
  return (
    <div
      className={cn(
        "card text-center py-8 px-6",
        className
      )}
      {...props}
      role="alert"
    >
      <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-danger/10 text-danger">
        {icon || <AlertTriangle size={24} strokeWidth={2} />}
      </div>
      <h3 className="text-lg font-semibold text-primary">{title}</h3>
      <p className="mt-2 text-sm text-secondary">{message}</p>
      {onRetry && (
        <Button
          variant="primary"
          leftIcon={<RefreshCw size={16} />}
          className="mt-4"
          onClick={onRetry}
        >
          {retryLabel}
        </Button>
      )}
    </div>
  );
}