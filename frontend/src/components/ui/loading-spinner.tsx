import { cn } from "@/lib/utils";

interface LoadingSpinnerProps {
  className?: string;
  size?: "sm" | "md" | "lg";
  label?: string;
}

const sizes = {
  sm: "h-4 w-4 border-2",
  md: "h-6 w-6 border-2",
  lg: "h-10 w-10 border-[3px]",
};

export function LoadingSpinner({ className, size = "md", label }: LoadingSpinnerProps) {
  return (
    <div className={cn("inline-flex items-center gap-2", className)} role="status">
      <span
        className={cn(
          "inline-block animate-spin rounded-full border-emerald-400 border-t-transparent",
          sizes[size]
        )}
      />
      {label && <span className="text-sm text-slate-600">{label}</span>}
      <span className="sr-only">{label || "Loading"}</span>
    </div>
  );
}
