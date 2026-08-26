import { cn } from "@/lib/utils";
import { LoadingSpinner } from "./loading-spinner";

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "outline" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
  isLoading?: boolean;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
}

export function Button({
  children,
  className,
  variant = "primary",
  size = "md",
  isLoading,
  leftIcon,
  rightIcon,
  disabled,
  ...props
}: ButtonProps) {
  const variants = {
    primary:
      "bg-emerald-600 text-white shadow-sm hover:bg-emerald-700 focus:ring-emerald-500/30 active:bg-emerald-800",
    secondary:
      "bg-slate-900/5 text-slate-900 hover:bg-slate-900/10 focus:ring-slate-500/20",
    outline:
      "border border-slate-200 bg-white/50 text-slate-700 hover:border-emerald-300 hover:bg-emerald-50/50 hover:text-emerald-700 focus:ring-emerald-500/20",
    ghost:
      "bg-transparent text-slate-600 hover:bg-slate-100 hover:text-slate-900 focus:ring-slate-500/20",
    danger:
      "bg-rose-50 text-rose-700 hover:bg-rose-100 focus:ring-rose-500/30 border border-rose-200",
  };

  const sizes = {
    sm: "h-8 px-3 text-xs",
    md: "h-10 px-4 text-sm",
    lg: "h-12 px-6 text-base",
  };

  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-xl font-medium transition-all duration-200",
        "focus:outline-none focus:ring-4 focus:ring-offset-1",
        "disabled:pointer-events-none disabled:opacity-50",
        variants[variant],
        sizes[size],
        className
      )}
      disabled={disabled || isLoading}
      {...props}
    >
      {isLoading ? (
        <>
          <LoadingSpinner size="sm" />
          {children}
        </>
      ) : (
        <>
          {leftIcon}
          {children}
          {rightIcon}
        </>
      )}
    </button>
  );
}
