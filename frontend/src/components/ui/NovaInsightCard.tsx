"use client";

import { cn } from "@/lib/utils";
import { Sparkles } from "lucide-react";

interface NovaInsightCardProps {
  summary: string;
  onChatClick?: () => void;
}

export function NovaInsightCard({ summary, onChatClick }: NovaInsightCardProps) {
  return (
    <div className="glass rounded-2xl p-6 relative overflow-hidden transition-all duration-300 hover:shadow-glass/80">
      {/* Gradient overlay */}
      <div className="absolute inset-0 bg-gradient-to-br from-emerald-50/20 to-cyan-50/15 pointer-events-none" />

      <div className="flex gap-4">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-emerald-50/20 text-emerald-600 backdrop-blur-sm">
          <Sparkles size={18} />
        </div>
        <div>
          <p className="text-sm leading-relaxed text-slate-800">{summary}</p>
          {onChatClick && (
            <button
              onClick={onChatClick}
              className="mt-3 inline-flex items-center gap-2 text-xs font-medium text-emerald-600 hover:text-emerald-800"
            >
              Chat with Nova <span aria-hidden="true">→</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}