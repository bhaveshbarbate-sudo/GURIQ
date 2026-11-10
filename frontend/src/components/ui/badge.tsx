import { cn } from "@/lib/utils";

interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  children: React.ReactNode;
  variant?: "default" | "success" | "warning" | "info" | "neutral" | "danger";
}

export function Badge({ children, className, variant = "default", ...props }: BadgeProps) {
  const variants = {
    default: "bg-guriq/10 text-guriq",
    success: "bg-success/10 text-success",
    warning: "bg-warning/10 text-warning",
    info: "bg-slate-green/10 text-slate-green",
    neutral: "bg-slate-100 text-slate-700",
    danger: "bg-danger/10 text-danger",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium",
        variants[variant],
        className
      )}
      {...props}
    >
      {children}
    </span>
  );
}
