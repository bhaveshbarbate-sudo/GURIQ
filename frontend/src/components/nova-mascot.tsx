"use client";

import { cn } from "@/lib/utils";

interface NovaMascotProps {
  className?: string;
  size?: "xs" | "sm" | "md" | "lg" | "xl" | "2xl";
  variant?: "default" | "focused" | "encouraging" | "celebrating";
}

const sizeClasses = {
  xs: "h-6 w-6",
  sm: "h-10 w-10",
  md: "h-14 w-14",
  lg: "h-20 w-20",
  xl: "h-28 w-28",
  "2xl": "h-40 w-40",
};

/**
 * Nova Plush Mascot — a cute, focused stuffed-ball/plush character.
 * Reusable across FloatingNova, NovaChat, Dashboard, and other contextual placements.
 *
 * Visual characteristics:
 * - Soft rounded stuffed-ball silhouette
 * - Cute but not childish
 * - Focused and friendly expression
 * - Soft plush-like appearance with subtle shading
 * - Consistent with GURIQ's fantasy-inspired environment
 */
export function NovaMascot({ className, size = "md", variant = "default" }: NovaMascotProps) {
  const baseSize = sizeClasses[size];

  // Eye expressions per variant
  const eyes = {
    default: (
      <>
        {/* Left eye */}
        <ellipse cx="35" cy="42" rx="4.5" ry="5.5" fill="#101713" />
        {/* Right eye */}
        <ellipse cx="55" cy="42" rx="4.5" ry="5.5" fill="#101713" />
        {/* Pupils */}
        <ellipse cx="36" cy="41" rx="1.8" ry="2.2" fill="#FFFFFF" opacity="0.9" />
        <ellipse cx="56" cy="41" rx="1.8" ry="2.2" fill="#FFFFFF" opacity="0.9" />
      </>
    ),
    focused: (
      <>
        {/* Slightly narrowed eyes for focus */}
        <ellipse cx="35" cy="42" rx="4.5" ry="4" fill="#101713" />
        <ellipse cx="55" cy="42" rx="4.5" ry="4" fill="#101713" />
        <ellipse cx="36" cy="41" rx="1.5" ry="1.8" fill="#FFFFFF" opacity="0.9" />
        <ellipse cx="56" cy="41" rx="1.5" ry="1.8" fill="#FFFFFF" opacity="0.9" />
        {/* Small focus lines above eyes */}
        <path d="M26 34 Q35 30 44 34" stroke="#101713" strokeWidth="1.5" fill="none" opacity="0.4" />
        <path d="M46 34 Q55 30 64 34" stroke="#101713" strokeWidth="1.5" fill="none" opacity="0.4" />
      </>
    ),
    encouraging: (
      <>
        {/* Warm, gentle eyes */}
        <ellipse cx="35" cy="43" rx="5" ry="6" fill="#101713" />
        <ellipse cx="55" cy="43" rx="5" ry="6" fill="#101713" />
        <ellipse cx="36.5" cy="42" rx="2" ry="2.5" fill="#FFFFFF" opacity="0.95" />
        <ellipse cx="56.5" cy="42" rx="2" ry="2.5" fill="#FFFFFF" opacity="0.95" />
        {/* Gentle curve below eyes */}
        <path d="M30 49 Q35 51 40 49" stroke="#101713" strokeWidth="1" fill="none" opacity="0.3" />
        <path d="M50 49 Q55 51 60 49" stroke="#101713" strokeWidth="1" fill="none" opacity="0.3" />
      </>
    ),
    celebrating: (
      <>
        {/* Bright, sparkling eyes */}
        <ellipse cx="35" cy="41" rx="5" ry="6" fill="#101713" />
        <ellipse cx="55" cy="41" rx="5" ry="6" fill="#101713" />
        <ellipse cx="36" cy="39" rx="2.5" ry="3" fill="#FFFFFF" opacity="1" />
        <ellipse cx="56" cy="39" rx="2.5" ry="3" fill="#FFFFFF" opacity="1" />
        <ellipse cx="37.5" cy="38" rx="1" ry="1.2" fill="#FFFFFF" />
        <ellipse cx="57.5" cy="38" rx="1" ry="1.2" fill="#FFFFFF" />
        {/* Sparkle stars around */}
        <g fill="#087A63" opacity="0.8">
          <path d="M18 28 L20 33 L25 33 L21 36 L23 41 L18 38 L13 41 L15 36 L11 33 L16 33 Z" transform="scale(0.4)" />
          <path d="M72 28 L74 33 L79 33 L75 36 L77 41 L72 38 L67 41 L69 36 L65 33 L70 33 Z" transform="scale(0.4)" />
        </g>
      </>
    ),
  };

  // Mouth expressions per variant
  const mouth = {
    default: (
      <path
        d="M38 56 Q45 60 52 56"
        stroke="#101713"
        strokeWidth="2.5"
        fill="none"
        strokeLinecap="round"
        opacity="0.7"
      />
    ),
    focused: (
      <path
        d="M40 58 Q45 60 50 58"
        stroke="#101713"
        strokeWidth="2.5"
        fill="none"
        strokeLinecap="round"
        opacity="0.7"
      />
    ),
    encouraging: (
      <path
        d="M35 55 Q45 63 55 55"
        stroke="#101713"
        strokeWidth="3"
        fill="none"
        strokeLinecap="round"
        opacity="0.8"
      />
    ),
    celebrating: (
      <path
        d="M32 54 Q45 66 58 54"
        stroke="#101713"
        strokeWidth="3.5"
        fill="none"
        strokeLinecap="round"
        opacity="0.9"
      />
    ),
  };

  // Subtle blush marks for encouraging/celebrating
  const blush = {
    default: null,
    focused: null,
    encouraging: (
      <g opacity="0.4">
        <ellipse cx="22" cy="50" rx="6" ry="3.5" fill="#087A63" />
        <ellipse cx="68" cy="50" rx="6" ry="3.5" fill="#087A63" />
      </g>
    ),
    celebrating: (
      <g opacity="0.5">
        <ellipse cx="20" cy="48" rx="7" ry="4" fill="#087A63" />
        <ellipse cx="70" cy="48" rx="7" ry="4" fill="#087A63" />
      </g>
    ),
  };

  return (
    <svg
      className={cn(baseSize, "flex-shrink-0", className)}
      viewBox="0 0 90 90"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="Nova, your AI growth mentor"
    >
      <defs>
        {/* Soft plush texture gradient */}
        <radialGradient id="plushBody" cx="50%" cy="35%" r="65%">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity="1" />
          <stop offset="40%" stopColor="#F4F6F2" stopOpacity="1" />
          <stop offset="100%" stopColor="#E8E2D8" stopOpacity="1" />
        </radialGradient>
        {/* Subtle inner shadow for depth */}
        <radialGradient id="plushDepth" cx="50%" cy="55%" r="55%">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0" />
          <stop offset="60%" stopColor="#101713" stopOpacity="0.04" />
          <stop offset="100%" stopColor="#101713" stopOpacity="0.08" />
        </radialGradient>
        {/* Emerald accent gradient for accessories */}
        <linearGradient id="emeraldAccent" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#087A63" />
          <stop offset="100%" stopColor="#066754" />
        </linearGradient>
      </defs>

      {/* Soft drop shadow */}
      <ellipse
        cx="45"
        cy="82"
        rx="30"
        ry="6"
        fill="#101713"
        opacity="0.08"
        filter="blur(4px)"
      />

      {/* Main plush body — soft rounded silhouette */}
      <ellipse
        cx="45"
        cy="48"
        rx="36"
        ry="38"
        fill="url(#plushBody)"
        stroke="#E8E2D8"
        strokeWidth="1.5"
      />

      {/* Inner depth shading */}
      <ellipse
        cx="45"
        cy="52"
        rx="32"
        ry="34"
        fill="url(#plushDepth)"
      />

      {/* Subtle seam lines for plush texture */}
      <g stroke="#E8E2D8" strokeWidth="0.8" opacity="0.6">
        <path d="M45 14 Q45 48 45 82" fill="none" />
        <path d="M22 48 Q45 48 68 48" fill="none" />
      </g>

      {/* Eyes */}
      {eyes[variant]}

      {/* Blush marks */}
      {blush[variant]}

      {/* Mouth */}
      {mouth[variant]}

      {/* Small emerald accent — a tiny leaf/clover on side */}
      <g transform="translate(68, 20) rotate(-15)">
        <path
          d="M0 0 Q-4 -6 -2 -12 Q4 -8 0 0"
          fill="url(#emeraldAccent)"
          opacity="0.9"
        />
        <path
          d="M0 0 Q6 -4 10 -8 Q8 -2 0 0"
          fill="url(#emeraldAccent)"
          opacity="0.7"
        />
      </g>

      {/* Variant-specific accessories */}
      {variant === "celebrating" && (
        <g transform="translate(45, 12)">
          {/* Tiny celebration sparkles */}
          <g fill="#087A63" opacity="0.9">
            <path d="M-20 -10 L-18 -4 L-12 -4 L-16 0 L-14 6 L-20 4 L-26 6 L-24 0 L-28 -4 L-22 -4 Z" transform="scale(0.3)" />
            <path d="M15 -12 L17 -5 L23 -5 L19 -1 L21 5 L17 3 L11 5 L13 -1 L9 -5 L15 -5 Z" transform="scale(0.3)" />
          </g>
        </g>
      )}

      {variant === "focused" && (
        <g transform="translate(45, 12)">
          {/* Small thinking cloud */}
          <ellipse cx="-18" cy="-8" rx="6" ry="4" fill="#087A63" opacity="0.15" />
          <ellipse cx="-8" cy="-12" rx="8" ry="5" fill="#087A63" opacity="0.2" />
          <ellipse cx="4" cy="-8" rx="5" ry="3.5" fill="#087A63" opacity="0.15" />
        </g>
      )}
    </svg>
  );
}