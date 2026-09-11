"use client";

import { GlassStatCard } from "@/components/ui/GlassStatCard";
import { GlassCard } from "@/components/ui/GlassCard";
import { GrowthScoreCard } from "@/components/ui/GrowthScoreCard";
import { NovaInsightCard } from "@/components/ui/NovaInsightCard";
import { MissionFocusCard } from "@/components/ui/MissionFocusCard";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ProtectedRoute } from "@/components/protected-route";
import { getProfile, getRoadmap, getTodaysMissions, getUserProgress } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { MissionResponse, MissionsTodayResponse, ProfileResponse, RoadmapResponse, UserProgressResponse } from "@/lib/types";
import { formatDate, getInitials } from "@/lib/utils";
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
  const [progress, setProgress] = useState<UserProgressResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const [p, r, m, pr] = await Promise.all([
        getProfile().catch(() => null),
        getRoadmap().catch(() => null),
        getTodaysMissions().catch(() => null),
        getUserProgress().catch(() => null),
      ]);
      setProfile(p);
      setRoadmap(r);
      setMissions(m);
      setProgress(pr);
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
  const growthScore = progress?.growth_score ?? 74;
  const level = progress?.level ?? 3;
  const streak = progress?.current_streak ?? 12;
  const change = 8; // mock monthly change since not in API

  return (
    <div className="space-y-8 animate-fade-in-up">
      {/* Header */}
      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            Good {timeOfDay()}, {profile?.name || user?.email.split("@")[0] || "Explorer"}
          </h1>
          <p className="text-sm text-slate-500 mt-1">{formatDate(new Date())}</p>
        </div>
        <div className="flex items-center gap-3">
          <Link
            href="/nova"
            className="inline-flex items-center gap-2 rounded-xl px-5 py-2.5 text-sm font-medium text-emerald-700 bg-emerald-50/80 hover:bg-emerald-100/80 transition-colors backdrop-blur-sm"
          >
            <MessageCircle size={16} />
            Chat with Nova
          </Link>
          {!roadmap && (
            <Link
              href="/onboarding"
              className="inline-flex items-center gap-2 rounded-xl px-5 py-2.5 text-sm font-medium text-white bg-emerald-600 hover:bg-emerald-700 transition-colors shadow-sm"
            >
              <Sparkles size={16} />
              Setup Roadmap
            </Link>
          )}
        </div>
      </header>

      {/* Growth Score - Primary Focal Point */}
      <section>
        <GrowthScoreCard
          score={growthScore}
          level={level}
          streak={streak}
          change={change}
        />
      </section>

      {/* Stat Cards */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <GlassStatCard
          label="Today's missions"
          value={`${completedMissions}/${totalMissions}`}
          icon={ListTodo}
          href="/missions"
          trend={`${totalMissions > 0 ? Math.round((completedMissions / totalMissions) * 100) : 0}%`}
          trendUp={true}
        />
        <GlassStatCard
          label="Roadmap"
          value={roadmap?.summary ? "Active" : "Not started"}
          icon={Compass}
          href="/roadmap"
        />
        <GlassStatCard
          label="Focus area"
          value={roadmap?.goal || "Not set"}
          icon={BarChart3}
          href="/roadmap"
        />
        <GlassStatCard
          label="Next milestone"
          value={nextMilestone(roadmap)?.title ?? "—"}
          icon={Award}
          href="/roadmap"
        />
      </section>

      {/* Main Content Grid */}
      <section className="grid gap-6 lg:grid-cols-3">
        {/* Nova Insight - Primary Card */}
        <div className="lg:col-span-2">
          <GlassCard className="h-full">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">Nova's guidance</h2>
                <p className="text-sm text-slate-500">Your mentor's take on where to focus today.</p>
              </div>
              <Link
                href="/nova"
                className="text-xs font-medium text-emerald-600 hover:text-emerald-800"
              >
                Chat <ArrowRight size={12} className="inline ml-1" />
              </Link>
            </div>
            <NovaInsightCard
              summary={
                roadmap?.summary ||
                "Start by completing today's missions. Each step builds momentum toward your bigger goal."
              }
              onChatClick={() => router.push("/nova")}
            />
          </GlassCard>
        </div>

        {/* Profile Card */}
        <div>
          <GlassCard className="h-full">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">Profile</h2>
                <p className="text-sm text-slate-500">Your GURIQ identity.</p>
              </div>
              <Link
                href="/profile"
                className="text-xs font-medium text-emerald-600 hover:text-emerald-800"
              >
                View <ArrowRight size={12} className="inline ml-1" />
              </Link>
            </div>
            <div className="flex items-center gap-3">
              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-emerald-100 to-cyan-100 text-base font-bold text-emerald-700">
                {getInitials(profile?.name || user?.email)}
              </div>
              <div className="min-w-0">
                <p className="font-medium text-slate-900 truncate">
                  {profile?.name || "Explorer"}
                </p>
                <p className="text-xs text-slate-500 truncate">{user?.email}</p>
              </div>
            </div>
          </GlassCard>
        </div>
      </section>

      {/* Today's Missions - Focal Card */}
      <section>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-slate-900">Today's missions</h2>
          <Link
            href="/missions"
            className="inline-flex items-center gap-1 text-sm font-medium text-emerald-700 hover:underline"
          >
            View all <ArrowRight size={14} />
          </Link>
        </div>
        {missions && missions.missions.length > 0 ? (
          <MissionFocusCard
            missions={missions.missions}
            onViewAll={() => router.push("/missions")}
          />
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

function timeOfDay(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "morning";
  if (hour < 18) return "afternoon";
  return "evening";
}

function nextMilestone(roadmap: RoadmapResponse | null): { title: string } | null {
  if (!roadmap?.phases || roadmap.phases.length === 0) return null;
  const nextPhase = roadmap.phases[0];
  return { title: nextPhase.title || "Next phase" };
}