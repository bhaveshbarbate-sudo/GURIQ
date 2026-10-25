"use client";

import { ProtectedRoute } from "@/components/protected-route";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ErrorState } from "@/components/ui/error-state";
import { getProfile, getRoadmap, getTodaysMissions, getUserProgress, getUserAchievements } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  MissionResponse,
  MissionsTodayResponse,
  ProfileResponse,
  RoadmapResponse,
  UserProgressResponse,
  UserAchievementResponse,
} from "@/lib/types";
import { formatDate, getInitials } from "@/lib/utils";
import {
  ArrowRight,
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
  const [achievements, setAchievements] = useState<UserAchievementResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const [p, r, m, pr, a] = await Promise.all([
        getProfile().catch(() => null),
        getRoadmap().catch(() => null),
        getTodaysMissions().catch(() => null),
        // P0.5: progress is NOT silently swallowed. If it fails we must show
        // an honest "unavailable" state rather than invented numbers.
        getUserProgress(),
        getUserAchievements(),
      ]);
      setProfile(p);
      setRoadmap(r);
      setMissions(m);
      setProgress(pr);
      setAchievements(a);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load dashboard.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, []);

  if (loading) {
    return (
      <div className="min-h-[calc(100vh-288px)] flex items-center justify-center bg-[#F4F6F2]">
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
  // P0.5: these three values were previously `?? 74`, `?? 3`, `?? 12`.
  // Because the request was swallowed with .catch(() => null), ANY failure
  // (404, 500, network down) rendered a fabricated "Level 3, 12-day streak"
  // account that looked entirely real. We now show an explicit em-dash for
  // "no data" and let the error state above handle genuine failures.
  const growthScore = progress?.growth_score;
  const level = progress?.level;
  const streak = progress?.current_streak;

  // Find first incomplete mission for Today's Mission
  const todaysMission = missions?.missions.find((m) => !m.is_completed) ?? null;

  // Calculate completion percentage for secondary
  const completionPercentage = totalMissions > 0 ? Math.round((completedMissions / totalMissions) * 100) : 0;

  const unlockedCount = achievements?.unlocked ? Object.keys(achievements.unlocked).length : 0;

  return (
    <div className="min-h-[calc(100vh-288px)] bg-[#F4F6F2] p-6 space-y-8">
      {/* Header */}
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-4xl font-bold tracking-tight text-[#101713] sm:text-5xl">
            Good {timeOfDay()}, {profile?.name || user?.email.split("@")[0] || "Explorer"}
          </h1>
          <p className="text-sm text-[#101713]/60">{formatDate(new Date())}</p>
        </div>
        <Link
          href="/nova"
          className="inline-flex items-center gap-2 rounded-xl px-5 py-2.5 text-sm font-medium text-[#087A63] bg-[#087A63]/10 hover:bg-[#087A63]/20 transition-colors"
        >
          <MessageCircle size={18} />
          Chat with Nova
        </Link>
      </header>

      {/* Growth Pulse: Primary hero showing Growth Score, Level, Streak */}
      <section className="text-center">
        <div className="inline-flex items-center gap-8">
          {/* Growth Score */}
          <div className="space-y-2">
            <p className="text-xs text-[#101713]/40 tracking-wider font-mono tabular-nums">
              GROWTH SCORE
            </p>
            <p className="text-6xl font-bold text-[#101713] tracking-tight tabular-nums leading-none">
              {growthScore ?? "—"}
            </p>
          </div>
          {/* Level */}
          <div className="space-y-2">
            <p className="text-xs text-[#101713]/40 tracking-wider font-mono tabular-nums">
              LEVEL
            </p>
            <p className="text-4xl font-bold text-[#101713] tracking-tight tabular-nums leading-none">
              {level ?? "—"}
            </p>
          </div>
          {/* Streak */}
          <div className="space-y-2">
            <p className="text-xs text-[#101713]/40 tracking-wider font-mono tabular-nums">
              STREAK
            </p>
            <p className="text-4xl font-bold text-[#101713] tracking-tight tabular-nums leading-none">
              {streak ?? "—"}
            </p>
          </div>
        </div>
      </section>

      {/* Today's Mission: The single most important action item */}
      <section>
        <div className="mb-4">
          <h2 className="text-2xl font-semibold text-[#101713] tracking-tight">
            Today&apos;s Mission
          </h2>
        </div>
        {todaysMission ? (
          <div className="rounded-xl bg-white border border-[#101713]/10 p-6">
            <div className="flex items-start gap-4">
              <div className="flex-shrink-0">
                <ListTodo className="h-6 w-6 text-[#087A63]" />
              </div>
              <div>
                <h3 className="text-lg font-semibold text-[#101713] mb-1">
                  {todaysMission.title}
                </h3>
                <p className="text-sm text-[#101713]/60 line-clamp-2">
                  {todaysMission.description || 'No description available'}
                </p>
                {todaysMission.difficulty && (
                  <p className="mt-2 text-xs text-[#087A63] font-medium">
                    {todaysMission.difficulty}
                  </p>
                )}
              </div>
            </div>
          </div>
        ) : (
          <div className="rounded-xl bg-white border border-[#101713]/10 p-6 text-center">
            <p className="text-[#101713]/60">
              Complete your onboarding to receive today&apos;s mission
            </p>
            <Link
              href="/onboarding"
              className="mt-4 inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium text-[#087A63] bg-[#087A63]/10 hover:bg-[#087A63]/20"
            >
              Start Onboarding
              <ArrowRight size={14} className="ml-2" />
            </Link>
          </div>
        )}
      </section>

      {/* Nova Guidance: Integrated mentor insight tied to today's action */}
      <section>
        <div className="mb-4">
          <h2 className="text-2xl font-semibold text-[#101713] tracking-tight">
            Nova&apos;s Guidance
          </h2>
        </div>
        <div className="rounded-xl bg-white border border-[#101713]/10 p-6">
          <div className="space-y-4">
            <p className="text-sm text-[#101713]/40">
              Based on your focus today:
            </p>
            <p className="text-lg text-[#101713]/80 leading-relaxed">
              {todaysMission ? (
                `Focus on completing "${todaysMission.title}" to maintain your momentum.`
              ) : (
                'Complete your onboarding to unlock personalized daily missions that drive your growth forward.'
              )}
            </p>
            <div className="mt-4 flex items-center gap-3">
              <div className="flex-shrink-0">
                <MessageCircle className="h-5 w-5 text-[#087A63]" />
              </div>
              <Link
                href="/nova"
                className="text-sm font-medium text-[#087A63] hover:underline"
              >
                Chat with Nova for deeper insight
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Roadmap Context: Current phase progress and next milestone */}
      <section>
        <div className="mb-4">
          <h2 className="text-2xl font-semibold text-[#101713] tracking-tight">
            Roadmap Context
          </h2>
        </div>
        <div className="grid gap-4">
          {/* Current Phase */}
          <div className="rounded-xl bg-white border border-[#101713]/10 p-6">
            <div className="space-y-2">
              <p className="text-xs text-[#101713]/40 tracking-wider font-mono tabular-nums">
                CURRENT PHASE
              </p>
              <p className="text-xl font-semibold text-[#101713] tracking-tight tabular-nums">
                {roadmap?.phases?.[0]?.title || 'Not started'}
              </p>
            </div>
          </div>
          {/* Next Milestone */}
          <div className="rounded-xl bg-white border border-[#101713]/10 p-6">
            <div className="space-y-2">
              <p className="text-xs text-[#101713]/40 tracking-wider font-mono tabular-nums">
                NEXT MILESTONE
              </p>
              <p className="text-xl font-semibold text-[#101713] tracking-tight tabular-nums">
                {roadmap?.phases?.[1]?.title || '—'}
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Secondary: Recent achievements count, completion percentage */}
      <section>
        <div className="mb-4">
          <h2 className="text-2xl font-semibold text-[#101713] tracking-tight">
            Summary
          </h2>
        </div>
        <div className="grid gap-4">
          {/* Recent achievements count */}
          <div className="rounded-xl bg-white border border-[#101713]/10 p-6">
            <div className="space-y-2">
              <p className="text-xs text-[#101713]/40 tracking-wider font-mono tabular-nums">
                RECENT ACHIEVEMENTS
              </p>
              {achievements === null ? (
                <p className="text-sm text-[#101713]/60 italic">Loading…</p>
              ) : unlockedCount > 0 ? (
                <p className="text-xl font-semibold text-[#101713] tracking-tight tabular-nums">
                  {unlockedCount}
                </p>
              ) : (
                <p className="text-sm text-[#101713]/60">
                  No achievements yet
                </p>
              )}
            </div>
          </div>
          {/* Completion percentage */}
          <div className="rounded-xl bg-white border border-[#101713]/10 p-6">
            <div className="space-y-2">
              <p className="text-xs text-[#101713]/40 tracking-wider font-mono tabular-nums">
                COMPLETION
              </p>
              <p className="text-2xl font-bold text-[#101713] tracking-tight tabular-nums">
                {completionPercentage}%
              </p>
            </div>
          </div>
        </div>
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