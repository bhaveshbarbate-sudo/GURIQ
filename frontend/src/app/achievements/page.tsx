"use client";

import { ProgressBar } from "@/components/ui/progress-bar";
import { ProtectedRoute } from "@/components/protected-route";
import { getRoadmap, getTodaysMissions } from "@/lib/api";
import { RoadmapResponse } from "@/lib/types";
import { normalizePercent } from "@/lib/utils";
import { Award, Compass, ListTodo } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

/**
 * Achievements / badges are NOT yet exposed by the backend, so this page does
 * not fabricate any achievement data. It shows real progress signals that do
 * exist (missions, roadmap) plus a clearly-marked coming-soon state, and the
 * UI is structured so badges can be wired in later.
 */
export default function AchievementsPage() {
  return (
    <ProtectedRoute>
      <Achievements />
    </ProtectedRoute>
  );
}

function Achievements() {
  const [roadmap, setRoadmap] = useState<RoadmapResponse | null>(null);
  const [missionStats, setMissionStats] = useState({ done: 0, total: 0 });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([getRoadmap().catch(() => null), getTodaysMissions().catch(() => null)]).then(
      ([r, m]) => {
        setRoadmap(r);
        setMissionStats({
          done: m?.missions.filter((mm) => mm.is_completed).length ?? 0,
          total: m?.missions.length ?? 0,
        });
        setLoading(false);
      }
    );
  }, []);

  return (
    <div className="space-y-6">
      <header>
        <h1 className="font-display text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
          Achievements
        </h1>
        <p className="text-sm text-slate-500">Milestones that mark your growth journey.</p>
      </header>

      <section aria-label="Achievements coming soon" className="qm-surface">
        <div className="flex flex-col items-center justify-center gap-4 px-6 py-12 text-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-full bg-mist">
            <Award size={26} className="text-guriq" />
          </div>
          <div className="space-y-2">
            <h2 className="font-display text-lg font-semibold text-slate-900">
              Achievements are coming soon
            </h2>
            <p className="text-sm text-slate-500">
              GURIQ will recognize your consistency here — mission streaks, roadmap
              milestones, and reflection quality. This system is on the roadmap and
              will light up as it ships.
            </p>
          </div>
          <span className="inline-flex items-center rounded-full border border-emerald-200/70 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700">
            On the roadmap
          </span>
        </div>
      </section>

      {!loading && (
        <section aria-label="Current progress signals">
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-500">
            In the meantime — real progress so far
          </h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <Link href="/missions" className="group block">
              <div className="qm-surface p-5 transition-shadow duration-200 group-hover:shadow-[0_6px_16px_rgba(16,23,19,0.1)]">
                <div className="mb-3 flex items-center gap-2 text-sm font-medium text-slate-900">
                  <ListTodo size={16} className="text-emerald-600" />
                  Today&apos;s missions
                </div>
                {missionStats.total > 0 ? (
                  <ProgressBar
                    value={normalizePercent((missionStats.done / missionStats.total) * 100)}
                    label={`${missionStats.done} of ${missionStats.total} completed`}
                  />
                ) : (
                  <p className="text-sm text-slate-500">No missions scheduled for today yet.</p>
                )}
              </div>
            </Link>

            <Link href="/roadmap" className="group block">
              <div className="qm-surface p-5 transition-shadow duration-200 group-hover:shadow-[0_6px_16px_rgba(16,23,19,0.1)]">
                <div className="mb-3 flex items-center gap-2 text-sm font-medium text-slate-900">
                  <Compass size={16} className="text-emerald-600" />
                  Roadmap
                </div>
                {roadmap ? (
                  <p className="text-sm text-slate-700">
                    {roadmap.summary || "Your active roadmap"}
                  </p>
                ) : (
                  <p className="text-sm text-slate-500">
                    Create a roadmap to start tracking your path.
                  </p>
                )}
              </div>
            </Link>
          </div>
        </section>
      )}
    </div>
  );
}