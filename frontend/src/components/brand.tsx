import { cn } from "@/lib/utils";

interface GuriqLogoProps {
  className?: string;
  iconClassName?: string;
  showWordmark?: boolean;
  showTagline?: boolean;
  /** Render the mark + wordmark in a light-on-dark palette (for the forest sidebar / dark hero). */
  onDark?: boolean;
}

/**
 * GURIQ mountain mark + wordmark.
 * The reference uses an overlapping three-peak mountain with an emerald crest line,
 * not the old compass tile.
 */
export function GuriqLogo({
  className,
  iconClassName,
  showWordmark = true,
  showTagline = false,
  onDark = false,
}: GuriqLogoProps) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <span
        className={cn(
          "flex h-9 w-9 shrink-0 items-center justify-center rounded-xl shadow-sm",
          onDark
            ? "bg-white/10 ring-1 ring-white/15"
            : "bg-gradient-to-br from-emerald-500 to-cyan-500 shadow-emerald-500/20",
          iconClassName
        )}
      >
        <svg width="22" height="22" viewBox="0 0 32 32" fill="none" aria-hidden="true">
          {/* back peak */}
          <path d="M3 24 L12 10 L21 24 Z" fill={onDark ? "rgba(255,255,255,0.45)" : "#0F3424"} />
          {/* front peak */}
          <path d="M11 24 L20 8 L29 24 Z" fill={onDark ? "#fff" : "#14211A"} />
          {/* emerald crest line */}
          <path d="M11 24 L20 8 L29 24" stroke="#087A63" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" fill="none" />
          {/* snow cap */}
          <path d="M18 12 L20 8 L22 12 Z" fill={onDark ? "#087A63" : "#F4F6F2"} />
        </svg>
      </span>
      {showWordmark && (
        <span
          className={cn(
            "font-display text-lg font-bold tracking-tight",
            onDark ? "text-white" : "text-slate-900"
          )}
        >
          GURIQ
        </span>
      )}
      {showTagline && (
        <span
          className={cn(
            "text-[11px] font-medium",
            onDark ? "text-white/60" : "text-secondary"
          )}
        >
          Grow. Learn. Achieve.
        </span>
      )}
    </span>
  );
}
