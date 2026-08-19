"use client";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ProgressBar } from "@/components/ui/progress-bar";
import { ProtectedRoute } from "@/components/protected-route";
import { getProfile, getRoadmap, getTodaysMissions } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { MissionResponse, MissionsTodayResponse, ProfileResponse, RoadmapResponse } from "@/lib/types";
import { formatDate, getInitials, normalizePercent } from "@/lib/utils";
import {
  ArrowRight,
  Award,
  BarChart3,
  Compass,
  ListTodo,
  MessageCircle,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

export default function DashboardPage() {
  return (
    <ProtectedRoute>
      <Dashboard />
    </ProtectedRoute>
  );
}

function Dashboard() {
  const { user } = useAuth();
  const router = useRouter();
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [roadmap, setRoadmap] = useState<RoadmapResponse | null>(null);
  const [missions, setMissions] = useState<MissionsTodayResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const [p, r, m] = await Promise.all([
        getProfile().catch(() => null),
        getRoadmap().catch(() => null),
        getTodaysMissions().catch(() => null),
      ]);
      setProfile(p);
      setRoadmap(r);
      setMissions(m);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load dashboard.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  if (loading) {
    return (
      <div className="grid min-h-[50vh] place-items-center">
        <LoadingSpinner size="lg" label="Loading your dashboard…" />
      </div>
    );
  }

  if (error) {
    return <ErrorState title="Dashboard unavailable" message={error} onRetry={load} />;
  }

  const completedMissions =
    missions?.missions.filter((m) => m.is_completed).length ?? 0;
  const totalMissions = missions?.missions.length ?? 0;

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Good {timeOfDay()}, {profile?.name || user?.email.split("@")[0] || "Explorer"}
          </h1>
          <p className="text-sm text-slate-500">{formatDate(new Date())}</p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            href="/nova"
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-50 px-4 py-2 text-sm font-medium text-emerald-700 hover:bg-emerald-100 transition-colors"
          >
            <MessageCircle size={16} />
            Chat with Nova
          </Link>
          {!roadmap && (
            <Link
              href="/onboarding"
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 transition-colors shadow-sm"
            >
              <Sparkles size={16} />
              Setup Roadmap
            </Link>
          )}
        </div>
      </header>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Today's missions"
          value={`${completedMissions}/${totalMissions}`}
          icon={ListTodo}
          href="/missions"
        />
        <StatCard
          label="Roadmap"
          value={roadmap?.summary || "No active roadmap"}
          icon={Compass}
          href="/roadmap"
        />
        <StatCard
          label="Focus area"
          value={roadmap?.goal || "Not set"}
          icon={BarChart3}
          href="/roadmap"
        />
        <StatCard
          label="Next milestone"
          value={nextMilestone(roadmap)?.title ?? "—"}
          icon={Award}
          href="/roadmap"
        />
      </section>

      <section className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Nova's guidance</CardTitle>
            <CardDescription>Your mentor's take on where to focus today.</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="flex gap-4 rounded-xl bg-gradient-to-br from-emerald-50 to-cyan-50 p-5">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-white text-emerald-600 shadow-sm">
                <Sparkles size={18} />
              </div>
              <div>
                <p className="text-sm leading-relaxed text-slate-800">
                  {roadmap?.summary ||
                    "Start by completing today's missions. Each step builds momentum toward your bigger goal."}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Profile</CardTitle>
            <CardDescription>Your GURIQ identity.</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="flex items-center gap-3">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-gradient-to-br from-emerald-100 to-cyan-100 text-base font-bold text-emerald-700">
                {getInitials(profile?.name || user?.email)}
              </div>
              <div>
                <p className="font-medium text-slate-900">
                  {profile?.name || "Explorer"}
                </p>
                <p className="text-xs text-slate-500">{user?.email}</p>
              </div>
            </div>
          </CardContent>
        </Card>
      </section>

      <section>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-slate-900">Today's missions</h2>
          <Link href="/missions" className="inline-flex items-center gap-1 text-sm font-medium text-emerald-700 hover:underline">
            View all <ArrowRight size={14} />
          </Link>
        </div>
        {missions && missions.missions.length > 0 ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {missions.missions.slice(0, 6).map((mission) => (
              <MissionCard key={mission.id} mission={mission} />
            ))}
          </div>
        ) : (
          <EmptyState
            icon={ListTodo}
            title="No missions yet"
            description="Nova will generate today's missions once your roadmap is ready."
            actionLabel="Go to missions"
            onAction={() => router.push("/missions")}
          />
        )}
      </section>
    </div>
  );
}

function StatCard({
  label,
  value,
  icon: Icon,
  href,
}: {
  label: string;
  value: string;
  icon: React.ElementType;
  href: string;
}) {
  return (
    <Link href={href} className="group block">
      <Card className="h-full transition-transform duration-200 group-hover:-translate-y-0.5">
        <CardContent className="flex items-start justify-between p-5">
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-slate-500">{label}</p>
            <p className="mt-1 text-lg font-semibold text-slate-900 line-clamp-2">{value}</p>
          </div>
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600">
            <Icon size={18} />
          </div>
        </CardContent>
      </Card>
    </Link>
  );
}

function MissionCard({ mission }: { mission: MissionResponse }) {
  return (
    <Card className={`transition-opacity ${mission.is_completed ? "opacity-70" : ""}`}>
      <CardContent className="p-5">
        <div className="mb-2 flex items-center justify-between">
          <span
            className={`inline-flex h-2 w-2 rounded-full ${
              mission.is_completed ? "bg-emerald-500" : "bg-amber-400"
            }`}
          />
          <span className="text-xs text-slate-400">{mission.difficulty}</span>
        </div>
        <h3 className="text-sm font-medium text-slate-900 line-clamp-2">{mission.title}</h3>
        {mission.description && (
          <p className="mt-1 line-clamp-2 text-xs text-slate-500">{mission.description}</p>
        )}
      </CardContent>
    </Card>
  );
}

function timeOfDay(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "morning";
  if (hour < 18) return "afternoon";
  return "evening";
}

function nextMilestone(roadmap: RoadmapResponse | null): { title: string } | null {
  if (!roadmap?.phases || roadmap.phases.length === 0) return null;
  // Since there are no tasks in the current backend schema,
  // we treat the first phase as the next milestone for now.
  // In a real scenario, we might track phase completion status.
  const nextPhase = roadmap.phases[0];
  return { title: nextPhase.title || "Next phase" };
}
