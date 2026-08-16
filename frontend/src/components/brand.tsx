import { cn } from "@/lib/utils";
import { Compass } from "lucide-react";

interface GuriqLogoProps {
  className?: string;
  iconClassName?: string;
  showWordmark?: boolean;
}

export function GuriqLogo({ className, iconClassName, showWordmark = true }: GuriqLogoProps) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <span
        className={cn(
          "flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500 to-cyan-500 text-white shadow-sm shadow-emerald-500/20",
          iconClassName
        )}
      >
        <Compass size={18} strokeWidth={2.4} />
      </span>
      {showWordmark && (
        <span className="font-display text-lg font-bold tracking-tight text-slate-900">GURIQ</span>
      )}
    </span>
  );
}
