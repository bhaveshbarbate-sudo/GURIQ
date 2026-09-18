"use client";

import { cn } from "@/lib/utils";
import Link from "next/link";
import { ArrowRight, ListTodo, Sparkles } from "lucide-react";

interface MissionFocusCardProps {
  missions: Array<{
    id: number;
    title: string;
    description?: string;
    difficulty: string;
    is_completed: boolean;
  }>;
  onViewAll?: () => void;
}

export function MissionFocusCard({ missions, onViewAll }: MissionFocusCardProps) {
  const completedMissions = missions.filter(m => m.is_completed).length;
  const totalMissions = missions.length;

  return (
    <div className="glass rounded-2xl p-6 relative overflow-hidden transition-all duration-300 hover:shadow-glass/80">
      {/* Gradient overlay */}
      <div className="absolute inset-0 bg-gradient-to-br from-emerald-50/20 to-cyan-50/15 pointer-events-none" />

      <div className="space-y-4">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-emerald-50/20 text-emerald-600 backdrop-blur-sm">
              <ListTodo size={18} />
            </div>
            <h2 className="text-lg font-semibold text-slate-900">Today&apos;s Missions</h2>
          </div>
          {onViewAll && (
            <button
              onClick={onViewAll}
              className="text-xs font-medium text-emerald-600 hover:text-emerald-800"
            >
              View all <ArrowRight size={14} className="ml-1" />
            </button>
          )}
        </div>

        {/* Progress */}
        <div className="flex items-center gap-4">
          <div className="w-3 h-3 rounded-full bg-emerald-500" />
          <div className="flex-1">
            <div className="w-full bg-slate-200/50 rounded-full h-2.5 overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-emerald-400 to-cyan-400 transition-all duration-500"
                style={{ width: `${totalMissions > 0 ? (completedMissions / totalMissions) * 100 : 0}%` }}
              ></div>
            </div>
          </div>
          <div className="text-xs font-medium text-slate-500">
            {completedMissions}/{totalMissions} completed
          </div>
        </div>

        {/* Mission list (max 3) */}
        <div className="space-y-3">
          {missions.slice(0, 3).map(mission => (
            <Link
              key={mission.id}
              href="/missions"
              className="group block"
            >
              <div className={cn(
                "glass rounded-xl p-4",
                "transition-all duration-200 group-hover:-translate-y-0.5 group-hover:shadow-glass/80",
              )}>
                <div className="flex items-start gap-3">
                  <div className="flex h-8 w-8 items-center justify-center rounded-full bg-emerald-50/30 text-emerald-600 backdrop-blur-sm shrink-0">
                    <span
                      className={`inline-flex h-2 w-2 rounded-full ${
                        mission.is_completed ? "bg-emerald-500" : "bg-amber-400"
                      }`}
                    />
                  </div>
                  <div className="flex-1">
                    <h3 className="text-sm font-medium text-slate-900 line-clamp-1">{mission.title}</h3>
                    {mission.description && (
                      <p className="mt-1 line-clamp-2 text-xs text-slate-500">{mission.description}</p>
                    )}
                    <p className="mt-2 text-xs text-slate-400">{mission.difficulty}</p>
                  </div>
                </div>
              </div>
            </Link>
          ))}
          {missions.length === 0 && (
            <div className="text-center py-8">
              <p className="text-sm text-slate-500">
                No missions yet. Nova will generate today&#39;s missions once your roadmap is ready.
              </p>
              <Link
                href="/missions"
                onClick={onViewAll}
                className="mt-3 inline-flex items-center gap-2 text-xs font-medium text-emerald-600 hover:text-emerald-800"
              >
                Go to missions <ArrowRight size={14} className="ml-1" />
              </Link>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}