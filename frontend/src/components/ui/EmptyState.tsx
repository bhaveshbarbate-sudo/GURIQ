import { cn } from "@/lib/utils";
import type { LucideIcon } from "lucide-react";
import { Button } from "./button";

export interface EmptyStateProps {
  icon?: LucideIcon;
  title: string;
  description?: string;
  actionLabel?: string;
  onAction?: () => void;
  className?: string;
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  actionLabel,
  onAction,
  className,
}: EmptyStateProps) {
  return (
    <div className={cn("qm-empty-state", className)}>
      {Icon && <Icon className="qm-empty-state__icon" strokeWidth={1.5} aria-hidden="true" />}
      <h3 className="qm-empty-state__title">{title}</h3>
      {description && <p className="qm-empty-state__description">{description}</p>}
      {actionLabel && onAction && (
        <Button
          variant="primary"
          size="sm"
          className="qm-empty-state__action"
          onClick={onAction}
        >
          {actionLabel}
        </Button>
      )}
    </div>
  );
}
