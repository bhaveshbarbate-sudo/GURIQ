"use client";

import { cn } from "@/lib/utils";

export interface AreaChartProps {
  data: { label: string; value: number }[];
  color?: "primary" | "success" | "warning" | "danger" | "emerald";
  height?: number;
  showGrid?: boolean;
  showArea?: boolean;
  showLine?: boolean;
  className?: string;
  animate?: boolean;
}

const colors = {
  primary: { stroke: "var(--color-primary)", fill: "rgba(8, 122, 99, 0.15)" },
  success: { stroke: "var(--color-success)", fill: "rgba(15, 118, 110, 0.15)" },
  warning: { stroke: "var(--color-warning)", fill: "rgba(154, 91, 0, 0.15)" },
  danger: { stroke: "var(--color-danger)", fill: "rgba(180, 35, 24, 0.15)" },
  emerald: { stroke: "var(--color-emerald)", fill: "rgba(8, 122, 99, 0.15)" },
  amber: { stroke: "var(--color-amber)", fill: "rgba(245, 158, 11, 0.15)" },
  blue: { stroke: "var(--color-blue)", fill: "rgba(59, 130, 246, 0.15)" },
  orange: { stroke: "var(--color-orange)", fill: "rgba(249, 115, 22, 0.15)" },
};

export function AreaChart({
  data,
  color = "primary",
  height = 200,
  showGrid = true,
  showArea = true,
  showLine = true,
  className,
  animate = true
}: AreaChartProps) {
  if (data.length === 0) {
    return (
      <div className={cn("h-[200px] flex items-center justify-center bg-muted/30 rounded-xl", className)}>
        <p className="text-sm text-muted">No data available</p>
      </div>
    );
  }

  const { stroke, fill } = colors[color];
  const maxValue = Math.max(...data.map((d) => d.value), 1);
  const minValue = Math.min(...data.map((d) => d.value), 0);
  const range = maxValue - minValue || 1;

  const padding = { top: 20, right: 30, bottom: 40, left: 50 };
  const innerWidth = 100;
  const innerHeight = 100;

  const getX = (index: number) => padding.left + (index / (data.length - 1 || 1)) * (innerWidth - padding.left - padding.right);
  const getY = (value: number) => padding.top + (1 - (value - minValue) / range) * (innerHeight - padding.top - padding.bottom);

  const points = data.map((d, i) => `${getX(i)}% ${getY(d.value)}%`).join(" ");
  const areaPoints = [
    `${padding.left}% ${innerHeight - padding.bottom}%`,
    ...data.map((d, i) => `${getX(i)}% ${getY(d.value)}%`),
    `${padding.left + (innerWidth - padding.left - padding.right)}% ${innerHeight - padding.bottom}%`,
  ].join(" ");

  return (
    <div className={cn("relative w-full", className)} style={{ height: `${height}px` }}>
      <svg
        viewBox={`0 0 ${100 + padding.left + padding.right} ${100 + padding.top + padding.bottom}`}
        className="w-full h-full"
        preserveAspectRatio="none"
      >
        <defs>
          {showArea && (
            <linearGradient id={`areaGradient${color}`} x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor={fill} stopOpacity="1" />
              <stop offset="100%" stopColor={fill} stopOpacity="0" />
            </linearGradient>
          )}
          {animate && (
            <style>{`
              .chart-line { stroke-dasharray: 1000; stroke-dashoffset: 1000; animation: drawLine 1s ease-out forwards; }
              .chart-area { opacity: 0; animation: fadeIn 0.8s ease-out 0.3s forwards; }
              @keyframes drawLine { to { stroke-dashoffset: 0; } }
              @keyframes fadeIn { to { opacity: 1; } }
            `}</style>
          )}
        </defs>

        {showGrid && (
          <g stroke="var(--color-sage)" strokeWidth="0.5" opacity="0.6">
            {[0, 0.25, 0.5, 0.75, 1].map((ratio, i) => (
              <line
                key={i}
                x1={`${padding.left}%`}
                y1={`${padding.top + ratio * (innerHeight - padding.top - padding.bottom)}%`}
                x2={`${padding.left + innerWidth - padding.right}%`}
                y2={`${padding.top + ratio * (innerHeight - padding.top - padding.bottom)}%`}
              />
            ))}
            {data.map((_, i) => (
              <line
                key={`v${i}`}
                x1={`${getX(i)}%`}
                y1={`${padding.top}%`}
                x2={`${getX(i)}%`}
                y2={`${innerHeight - padding.bottom}%`}
              />
            ))}
          </g>
        )}

        <g fontSize="10" fill="var(--color-slate)" fontFamily="var(--font-body)">
          {[1, 0.75, 0.5, 0.25, 0].map((ratio, i) => (
            <text
              key={i}
              x={`${padding.left - 10}%`}
              y={`${padding.top + ratio * (innerHeight - padding.top - padding.bottom)}%`}
              textAnchor="end"
              dominantBaseline="middle"
            >
              {Math.round(minValue + ratio * range)}
            </text>
          ))}
        </g>

        <g fontSize="10" fill="var(--color-slate)" fontFamily="var(--font-body)" textAnchor="middle">
          {data.map((d, i) => (
            <text
              key={i}
              x={`${getX(i)}%`}
              y={`${innerHeight - padding.bottom + 25}%`}
            >
              {d.label}
            </text>
          ))}
        </g>

        {showArea && (
          <path
            d={`M ${areaPoints}`}
            fill={`url(#areaGradient${color})`}
            className={animate ? "chart-area" : ""}
          />
        )}

        {showLine && (
          <path
            d={`M ${points}`}
            fill="none"
            stroke={stroke}
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
            className={animate ? "chart-line" : ""}
          />
        )}

        <g>
          {data.map((d, i) => (
            <g key={i}>
              <circle
                cx={`${getX(i)}%`}
                cy={`${getY(d.value)}%`}
                r="4"
                fill={stroke}
                stroke="#FFFFFF"
                strokeWidth="2"
                className="hover:r-5 transition-all duration-200"
              />
              <title>{d.label}: {d.value}</title>
            </g>
          ))}
        </g>
      </svg>
    </div>
  );
}

export interface SparklineProps {
  data: number[];
  color?: "primary" | "success" | "warning" | "danger" | "emerald";
  height?: number;
  width?: number;
  className?: string;
}

export function Sparkline({ data, color = "primary", height = 40, width = 120, className }: SparklineProps) {
  if (data.length === 0) return null;

  const { stroke } = colors[color];
  const maxValue = Math.max(...data, 1);
  const minValue = Math.min(...data, 0);
  const range = maxValue - minValue || 1;

  const padding = 2;
  const points = data.map((value, i) => {
    const x = padding + (i / (data.length - 1 || 1)) * (width - 2 * padding);
    const y = height - padding - ((value - minValue) / range) * (height - 2 * padding);
    return `${x},${y}`;
  }).join(" ");

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      className={cn("overflow-visible", className)}
    >
      <path
        d={`M ${points}`}
        fill="none"
        stroke={stroke}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {data.length > 0 && (
        <circle
          cx={padding + (data.length - 1) / (data.length - 1 || 1) * (width - 2 * padding)}
          cy={height - padding - ((data[data.length - 1] - minValue) / range) * (height - 2 * padding)}
          r="3"
          fill={stroke}
        />
      )}
    </svg>
  );
}