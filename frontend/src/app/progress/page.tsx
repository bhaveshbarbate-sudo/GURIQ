"use client";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ProgressBar } from "@/components/ui/progress-bar";
import { ProtectedRoute } from "@/components/protected-route";
import { getRoadmap, getTodaysMissions } from "@/lib/api";
import { MissionResponse, MissionsTodayResponse, RoadmapResponse } from "@/lib/types";
import { normalizePercent } from "@/lib/utils";
import { BarChart3, Calendar, TrendingUp } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

export default function ProgressPage() {
  return (
    <ProtectedRoute>
      <Progress />
    </ProtectedRoute>
  );
}

function Progress() {
  const [roadmap, setRoadmap] = useState<RoadmapResponse | null>(null);
  const [missions, setMissions] = useState<MissionsTodayResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([getRoadmap().catch(() => null), getTodaysMissions().catch(() => null)]).then(
      ([r, m]) => {
        setRoadmap(r);
        setMissions(m);
        setLoading(false);
      }
    );
  }, []);

  const allMissions: MissionResponse[] = useMemo(() => missions?.missions ?? [], [missions]);
  const completedMissions = useMemo(
    () => allMissions.filter((m) => m.is_completed).length,
    [allMissions]
  );

  const phaseStats = useMemo(() => {
    if (!roadmap?.phases) return [];
    return roadmap.phases.map((phase, index) => {
      // Backend RoadmapPhaseResponse does not include tasks.
      // Use phase status if available, otherwise infer from order (first phase = in progress).
      const isCompleted = phase.status === "completed";
      const isCurrent = !isCompleted && index === 0;
      const progress = isCompleted ? 100 : isCurrent ? 25 : 0; // placeholder progress
      return { title: phase.title, total: 0, done: 0, progress };
    });
  }, [roadmap]);

  if (loading) {
    return (
      <div className="grid min-h-[50vh] place-items-center">
        <LoadingSpinner size="lg" label="Loading progress…" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">Progress</h1>
        <p className="text-sm text-slate-500">A calm view of where you are and what's ahead.</p>
      </header>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <MetricCard icon={TrendingUp} label="Today's completion" value={`${completedMissions}/${allMissions.length}`} />
        <MetricCard
          icon={BarChart3}
          label="Roadmap Duration"
          value={`${roadmap?.duration_days || 0} days`}
        />
        <MetricCard icon={Calendar} label="Phases completed" value={`${phaseStats.filter((p) => p.progress >= 100).length}/${phaseStats.length}`} />
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Roadmap phase progress</CardTitle>
            <CardDescription>Completion across each phase of your roadmap.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {phaseStats.length > 0 ? (
              phaseStats.map((phase, idx) => (
                <ProgressBar key={idx} value={phase.progress} label={phase.title} />
              ))
            ) : (
              <EmptyState icon={BarChart3} title="No phase data" description="Your roadmap will appear here once it has phases." />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent missions</CardTitle>
            <CardDescription>Your latest daily execution.</CardDescription>
          </CardHeader>
          <CardContent>
            {allMissions.length > 0 ? (
              <ul className="space-y-2">
                {allMissions.slice(0, 8).map((mission) => (
                  <li
                    key={mission.id}
                    className="flex items-center justify-between rounded-lg bg-slate-50/70 px-3 py-2 text-sm"
                  >
                    <span className={mission.is_completed ? "text-slate-500 line-through" : "text-slate-800"}>
                      {mission.title}
                    </span>
                    <span className="text-xs text-slate-400 capitalize">{mission.difficulty}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState icon={TrendingUp} title="No mission history" description="Complete missions to see your progress here." />
            )}
          </CardContent>
        </Card>
      </div>

      <section>
        <Card className="border-dashed border-slate-300 bg-slate-50/40">
          <CardHeader>
            <CardTitle>Future metrics</CardTitle>
            <CardDescription>
              Growth Score, XP, streaks, weekly reviews, and achievements are coming soon.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-slate-600">
              These systems are not yet available from the backend. The UI architecture is ready to display them as soon as the endpoints are live.
            </p>
          </CardContent>
        </Card>
      </section>
    </div>
  );
}

function MetricCard({
  icon: Icon,
  label,
  value,
}: {
  icon: React.ElementType;
  label: string;
  value: string;
}) {
  return (
    <Card>
      <CardContent className="flex items-center justify-between p-5">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">{label}</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">{value}</p>
        </div>
        <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600">
          <Icon size={20} />
        </div>
      </CardContent>
    </Card>
  );
}