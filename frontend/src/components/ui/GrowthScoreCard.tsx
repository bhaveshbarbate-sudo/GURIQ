"use client";

import { cn } from "@/lib/utils";
import { Sparkles, TrendingUp, Target } from "lucide-react";
import { designTokens } from "@/lib/design-tokens";

interface GrowthScoreCardProps {
  score: number;
  level: number;
  streak: number;
  change?: number;
}

export function GrowthScoreCard({ score, level, streak, change }: GrowthScoreCardProps) {
  const radius = 60;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (score / 100) * circumference;

  return (
    <div className={cn(
      "glass rounded-2xl p-6 relative overflow-hidden",
      "transition-all duration-300 hover:shadow-glass/80",
    )}>
      {/* Gradient overlay */}
      <div className="absolute inset-0 bg-gradient-to-br from-emerald-50/30 to-cyan-50/20 pointer-events-none" />

      <div className="relative flex flex-col items-center text-center">
        {/* Growth Score Ring */}
        <div className="relative mb-4">
          <svg width="140" height="140" className="transform -rotate-90">
            <circle
              cx="70"
              cy="70"
              r={radius}
              fill="none"
              stroke="rgba(15, 23, 42, 0.06)"
              strokeWidth="8"
            />
            <circle
              cx="70"
              cy="70"
              r={radius}
              fill="none"
              stroke="url(#growth-gradient)"
              strokeWidth="8"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={offset}
              className="transition-all duration-1000 ease-out"
            />
            <defs>
              <linearGradient id="growth-gradient" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#34D399" />
                <stop offset="100%" stopColor="#22D3EE" />
              </linearGradient>
            </defs>
          </svg>

          <div className="absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-4xl font-bold text-slate-900 tracking-tight">{score}</span>
            <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">Growth Score</span>
          </div>
        </div>

        {/* Level & Streak */}
        <div className="flex flex-wrap items-center justify-center gap-6 mt-4 pt-4 border-t border-slate-200/50">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-emerald-100 text-emerald-700">
              <Target size={16} />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-900">Level {level}</p>
              <p className="text-xs text-slate-500">Current</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-amber-100 text-amber-700">
              <TrendingUp size={16} />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-900">{streak} day{streak !== 1 ? "s" : ""}</p>
              <p className="text-xs text-slate-500">Streak</p>
            </div>
          </div>
          {change !== undefined && (
            <div className="flex items-center gap-2">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-cyan-100 text-cyan-700">
                <Sparkles size={16} />
              </div>
              <div>
                <p className={cn(
                  "text-sm font-semibold",
                  change >= 0 ? "text-emerald-700" : "text-rose-700"
                )}>
                  {change >= 0 ? "+" : ""}{change}% this month
                </p>
                <p className="text-xs text-slate-500">Change</p>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}