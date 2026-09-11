import { cn } from "@/lib/utils";

export interface ProgressRingProps {
  value: number;
  size?: number;
  strokeWidth?: number;
  trackColor?: string;
  progressColor?: string;
  className?: string;
  label?: string;
  labelClassName?: string;
}

function clampPercent(value: number) {
  if (Number.isNaN(value)) return 0;
  return Math.min(100, Math.max(0, value));
}

export function ProgressRing({
  value,
  size = 120,
  strokeWidth = 10,
  trackColor = "var(--color-muted)",
  progressColor = "var(--color-primary)",
  className,
  label,
  labelClassName,
}: ProgressRingProps) {
  const normalizedValue = clampPercent(value);
  const radius = Math.max(0, (size - strokeWidth) / 2);
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference * (1 - normalizedValue / 100);

  return (
    <div
      className={cn("qm-progress-ring", className)}
      style={{ width: size, height: size }}
      role="img"
      aria-label={label ?? `${normalizedValue}% complete`}
    >
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        aria-hidden="true"
        focusable="false"
      >
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={trackColor}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={progressColor}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={strokeDashoffset}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
        />
      </svg>
      {label && (
        <span
          className={cn("qm-progress-ring__label", labelClassName)}
        >
          {label}
        </span>
      )}
    </div>
  );
}
