"use client";

import { cn } from "@/lib/utils";

export function LandscapeBackground({
  className,
  variant = "hero",
  animated = true
}: {
  className?: string;
  variant?: "hero" | "final-cta" | "section";
  animated?: boolean;
}) {
  const variants = {
    hero: "absolute inset-0 -z-10",
    "final-cta": "absolute inset-0 -z-10",
    section: "absolute inset-0 -z-10 opacity-50",
  };

  return (
    <div className={cn(variants[variant], className)} aria-hidden="true">
      <svg
        viewBox="0 0 1200 600"
        className="w-full h-full"
        preserveAspectRatio="none"
      >
        <defs>
          <linearGradient id="skyGradient" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#F4F5EF" />
            <stop offset="50%" stopColor="#E8F0E9" />
            <stop offset="100%" stopColor="#DCE8DD" />
          </linearGradient>
          <linearGradient id="mountainFar" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#8FB8A5" />
            <stop offset="100%" stopColor="#6B9B85" />
          </linearGradient>
          <linearGradient id="mountainMid" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#5A8A75" />
            <stop offset="100%" stopColor="#3D6B58" />
          </linearGradient>
          <linearGradient id="mountainNear" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#2D5A45" />
            <stop offset="100%" stopColor="#1A3D2E" />
          </linearGradient>
          <linearGradient id="forestGradient" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#2D5A45" />
            <stop offset="100%" stopColor="#16422E" />
          </linearGradient>
          <radialGradient id="sunGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#FFD89B" stopOpacity="0.4" />
            <stop offset="50%" stopColor="#FFB86B" stopOpacity="0.15" />
            <stop offset="100%" stopColor="#FF9F3B" stopOpacity="0" />
          </radialGradient>
          <filter id="softShadow">
            <feDropShadow dx="0" dy="4" stdDeviation="8" floodColor="#101713" floodOpacity="0.1" />
          </filter>
        </defs>

        {/* Sky */}
        <rect width="1200" height="600" fill="url(#skyGradient)" />

        {/* Sun glow */}
        <circle
          cx="950"
          cy="120"
          r="180"
          fill="url(#sunGlow)"
          className={animated ? "animate-pulse-slow" : ""}
        />

        {/* Sun */}
        <circle
          cx="950"
          cy="120"
          r="60"
          fill="#FFF5E0"
          className={animated ? "animate-float-slow" : ""}
        />

        {/* Distant mountains - Layer 1 (farthest) */}
        <path
          d="M0,380
             C150,320 250,360 400,330
             C550,300 650,350 800,320
             C950,290 1050,330 1200,310
             L1200,600 L0,600 Z"
          fill="url(#mountainFar)"
          opacity="0.5"
        />

        {/* Distant mountains - Layer 2 */}
        <path
          d="M0,400
             C180,350 300,390 450,360
             C600,330 720,380 900,350
             C1080,320 1200,360 1200,380
             L1200,600 L0,600 Z"
          fill="url(#mountainMid)"
          opacity="0.6"
        />

        {/* Mid-ground mountains - Layer 3 */}
        <path
          d="M0,440
             C200,380 350,430 550,400
             C750,370 880,420 1050,390
             C1200,360 1200,420 1200,460
             L1200,600 L0,600 Z"
          fill="url(#mountainNear)"
          opacity="0.7"
        />

        {/* Foreground forest silhouettes */}
        <g filter="url(#softShadow)">
          {/* Tree cluster 1 */}
          <g fill="#1A3D2E" opacity="0.85">
            <path d="M80,580 L120,420 L160,580 Z" />
            <path d="M100,580 L135,390 L170,580 Z" />
            <path d="M120,580 L150,360 L180,580 Z" />
          </g>

          {/* Tree cluster 2 */}
          <g fill="#16422E" opacity="0.9">
            <path d="M300,580 L340,430 L380,580 Z" />
            <path d="M320,580 L360,400 L400,580 Z" />
            <path d="M340,580 L375,370 L410,580 Z" />
          </g>

          {/* Tree cluster 3 */}
          <g fill="#1A3D2E" opacity="0.85">
            <path d="M520,580 L560,440 L600,580 Z" />
            <path d="M540,580 L580,410 L620,580 Z" />
            <path d="M560,580 L595,380 L630,580 Z" />
          </g>

          {/* Tree cluster 4 */}
          <g fill="#16422E" opacity="0.9">
            <path d="M750,580 L790,430 L830,580 Z" />
            <path d="M770,580 L815,400 L860,580 Z" />
            <path d="M790,580 L830,370 L870,580 Z" />
          </g>

          {/* Tree cluster 5 */}
          <g fill="#1A3D2E" opacity="0.85">
            <path d="M980,580 L1020,450 L1060,580 Z" />
            <path d="M1000,580 L1040,420 L1080,580 Z" />
            <path d="M1020,580 L1055,390 L1090,580 Z" />
          </g>

          {/* Tree cluster 6 */}
          <g fill="#16422E" opacity="0.9">
            <path d="M1120,580 L1150,440 L1180,580 Z" />
            <path d="M1135,580 L1165,410 L1195,580 Z" />
          </g>
        </g>

        {/* Subtle foreground grass/hills */}
        <path
          d="M0,580
             C100,570 200,590 300,575
             C400,560 500,585 600,570
             C700,555 800,580 900,565
             C1000,550 1100,575 1200,560
             L1200,600 L0,600 Z"
          fill="#0F3424"
          opacity="0.4"
        />

        {/* Light rays from sun */}
        <g stroke="#FFD89B" strokeWidth="1" opacity="0.08" className={animated ? "animate-pulse-slow" : ""}>
          <line x1="950" y1="180" x2="850" y2="300" />
          <line x1="950" y1="180" x2="900" y2="320" />
          <line x1="950" y1="180" x2="950" y2="340" />
          <line x1="950" y1="180" x2="1000" y2="320" />
          <line x1="950" y1="180" x2="1050" y2="300" />
        </g>
      </svg>
    </div>
  );
}