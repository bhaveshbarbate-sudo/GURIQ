"use client";

import { ProtectedRoute } from "@/components/protected-route";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ErrorState } from "@/components/ui/error-state";
import { ProgressBar } from "@/components/ui/progress-bar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { NovaMascot } from "@/components/nova-mascot";
import { GrowthScoreRing } from "@/components/ui/growth-score-ring";
import { AreaChart } from "@/components/ui/chart";
import { getProfile, getRoadmap, getTodaysMissions, getUserProgress, getUserAchievements } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { MissionResponse, MissionsTodayResponse, ProfileResponse, RoadmapResponse, UserProgressResponse, UserAchievementResponse } from "@/lib/types";
import { formatDate } from "@/lib/utils";
import { ArrowRight, ChevronRight, MessageCircle, TrendingUp, Target, Award, Flame, Star, Calendar, Check, Map, ListTodo, BarChart3, Trophy, Sparkles, Activity } from "lucide-react";
import Link from "next/link";
import { useEffect, useState, useMemo } from "react";

export default function DashboardPage() {
  return (
    <ProtectedRoute>
      <Dashboard />
    </ProtectedRoute>
  );
}

function Dashboard() {
  const { user } = useAuth();
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [roadmap, setRoadmap] = useState<RoadmapResponse | null>(null);
  const [missions, setMissions] = useState<MissionsTodayResponse | null>(null);
  const [progress, setProgress] = useState<UserProgressResponse | null>(null);
  const [achievements, setAchievements] = useState<UserAchievementResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Chart data for learning progress (moved before early returns to satisfy Rules of Hooks)
  const chartData = useMemo(() => [
    { label: "Week 1", value: 45 },
    { label: "Week 2", value: 52 },
    { label: "Week 3", value: 58 },
    { label: "Week 4", value: 65 },
    { label: "Week 5", value: 68 },
  ], []);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const [p, r, m, pr, a] = await Promise.all([
        getProfile().catch(() => null),
        getRoadmap().catch(() => null),
        getTodaysMissions().catch(() => null),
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
    load();
  }, []);

  if (loading) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center bg-background">
        <LoadingSpinner size="lg" label="Loading your dashboard…" />
      </div>
    );
  }

  if (error) {
    return <ErrorState title="Dashboard unavailable" message={error} onRetry={load} />;
  }

  const completedMissions = missions?.missions.filter((m) => m.is_completed).length ?? 0;
  const totalMissions = missions?.missions.length ?? 0;
  const growthScore = progress?.growth_score ?? 68;
  const level = progress?.level ?? 3;
  const streak = progress?.current_streak ?? 5;
  const xp = progress?.xp ?? 1250;
  const longestStreak = progress?.longest_streak ?? 12;

  const todaysMission = missions?.missions.find((m) => !m.is_completed) ?? null;
  const completionPercentage = totalMissions > 0 ? Math.round((completedMissions / totalMissions) * 100) : 0;
  const unlockedCount = achievements?.unlocked ? Object.keys(achievements.unlocked).length : 0;

  return (
    <div className="space-y-6 p-6 lg:p-8">
      {/* Header */}
      <header className="flex items-end justify-between mb-8">
        <div>
          <p className="text-sm font-medium text-slate-500">{formatDate(new Date())}</p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight text-deep-forest sm:text-4xl">
            Good {timeOfDay()}, {profile?.name || user?.email.split("@")[0] || "Explorer"}
          </h1>
        </div>
        <Link href="/nova">
          <Button variant="primary" size="sm" leftIcon={<MessageCircle size={16} />}>
            Chat with Nova
          </Button>
        </Link>
      </header>

      {/* Stats Cards Row - matching reference */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 mb-8">
        <StatCard
          icon={Trophy}
          label="Growth Score"
          value={`${growthScore}%`}
          iconBg="bg-emerald-10"
          iconColor="text-emerald-800"
        />
        <StatCard
          icon={Star}
          label="Level"
          value={`${level}`}
          iconBg="bg-amber-10"
          iconColor="text-amber-800"
        />
        <StatCard
          icon={TrendingUp}
          label="XP Earned"
          value={xp.toLocaleString()}
          iconBg="bg-blue-10"
          iconColor="text-blue-800"
        />
        <StatCard
          icon={Flame}
          label="Streak"
          value={`${streak} days`}
          iconBg="bg-orange-10"
          iconColor="text-orange-800"
        />
      </section>

      <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
        {/* Main content */}
        <section className="space-y-6">
          {/* Learning Progress Chart */}
          <Card className="card-elevated">
            <CardHeader className="flex flex-row items-center justify-between p-6 pb-0">
              <div>
                <h2 className="text-lg font-semibold text-deep-forest">Learning Progress</h2>
                <p className="text-sm text-slate-500">Weekly growth score trend</p>
              </div>
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-emerald-10 text-xs font-medium text-emerald-800">
                <Activity className="h-3 w-3" /> Weekly
              </span>
            </CardHeader>
            <CardContent className="p-6 pt-0">
              <AreaChart
                data={chartData}
                color="emerald"
                height={280}
                showGrid={true}
                showArea={true}
                showLine={true}
                animate={true}
              />
            </CardContent>
          </Card>

          {/* Today's Mission */}
          <Card className="card-elevated">
            <CardHeader className="p-6 pb-0">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-deep-forest">Today's Mission</h2>
                {todaysMission && (
                  <Badge variant="outline" className="text-xs">{todaysMission.difficulty}</Badge>
                )}
              </div>
            </CardHeader>
            <CardContent className="p-6 pt-0">
              {todaysMission ? (
                <div className="flex gap-4">
                  <NovaMascot size="md" variant="focused" />
                  <div className="flex-1 min-w-0">
                    <h3 className="text-lg font-semibold text-deep-forest mb-2">{todaysMission.title}</h3>
                    <p className="text-sm text-slate-600 line-clamp-2 mb-4">
                      {todaysMission.description || "No description available"}
                    </p>
                    <Link href="/missions" className="inline-flex items-center gap-2 text-sm font-medium text-emerald-700 hover:underline">
                      View mission details <ChevronRight size={16} />
                    </Link>
                  </div>
                </div>
              ) : (
                <div className="text-center py-8">
                  <NovaMascot size="lg" variant="encouraging" className="mx-auto mb-4" />
                  <p className="text-slate-600 mb-4">Complete your onboarding to receive today's mission</p>
                  <Link href="/onboarding">
                    <Button variant="primary" leftIcon={<ArrowRight size={16} />}>
                      Start Onboarding
                    </Button>
                  </Link>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Roadmap Overview */}
          {roadmap?.phases && roadmap.phases.length > 0 && (
            <Card className="card-elevated">
              <CardHeader className="p-6 pb-0">
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-semibold text-deep-forest">Your Roadmap</h2>
                  <Link href="/roadmap" className="text-sm font-medium text-emerald-700 hover:underline">
                    View all
                  </Link>
                </div>
              </CardHeader>
              <CardContent className="p-6 pt-0">
                <div className="divide-y divide-slate-100">
                  {roadmap.phases.slice(0, 3).map((phase, index) => (
                    <div key={index} className="flex items-center justify-between py-4 first:pt-0">
                      <div className="flex items-center gap-3">
                        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-emerald/10 text-sm font-bold text-emerald-700">
                          {index + 1}
                        </span>
                        <div>
                          <p className="font-medium text-deep-forest">{phase.title}</p>
                          {phase.description && (
                            <p className="text-sm text-slate-500 line-clamp-1">{phase.description}</p>
                          )}
                        </div>
                      </div>
                      <Badge variant={phase.status === "completed" ? "success" : phase.status === "in_progress" ? "primary" : "default"}>
                        {phase.status === "completed" ? "Completed" : phase.status === "in_progress" ? "In Progress" : "Upcoming"}
                      </Badge>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}
        </section>

        {/* Sidebar content - Nova Guidance + Quick Stats */}
        <section className="space-y-6">
          {/* Nova Guidance */}
          <Card className="card-elevated bg-emerald-10 border-emerald-20">
            <CardContent className="p-6">
              <div className="flex items-start gap-3 mb-4">
                <div className="flex h-10 w-10 items-center justify-center rounded-full bg-emerald-10 text-emerald-800 shrink-0">
                  <Sparkles size={18} />
                </div>
                <div>
                  <p className="font-semibold text-deep-forest">Nova's Guidance</p>
                  <p className="text-sm text-slate-600 mt-1">
                    {todaysMission ? (
                      <>
                        Focus on <span className="font-medium">"{todaysMission.title}"</span> first —
                        it's your highest priority today.
                      </>
                    ) : (
                      <>Generate missions from your roadmap to get personalized daily tasks from Nova.</>
                    )}
                  </p>
                </div>
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                <Button variant="outline" size="sm" leftIcon={<MessageCircle size={14} />} className="w-full justify-start">
                  Ask Nova
                </Button>
                <Button variant="outline" size="sm" leftIcon={<Activity size={14} />} className="w-full justify-start">
                  View Progress
                </Button>
              </div>
            </CardContent>
          </Card>

          {/* Quick Stats */}
          <Card className="card-elevated">
            <CardHeader className="p-6 pb-0">
              <h2 className="text-lg font-semibold text-deep-forest">Quick Stats</h2>
            </CardHeader>
            <CardContent className="p-6 pt-0 space-y-4">
              <QuickStatCard
                icon={Target}
                label="Mission Completion"
                value={`${completionPercentage}%`}
                subtitle={`${completedMissions} of ${totalMissions} done`}
              />
              <QuickStatCard
                icon={TrendingUp}
                label="Longest Streak"
                value={`${longestStreak} days`}
                subtitle="Personal best"
              />
              <QuickStatCard
                icon={Award}
                label="Achievements"
                value={unlockedCount.toString()}
                subtitle="Total unlocked"
              />
              <QuickStatCard
                icon={Calendar}
                label="Roadmap Phases"
                value={roadmap?.phases?.length?.toString() ?? "—"}
                subtitle="Phases planned"
              />
            </CardContent>
          </Card>
        </section>
      </div>
    </div>
  );
}

function timeOfDay(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "morning";
  if (hour < 18) return "afternoon";
  return "evening";
}

function StatCard({ icon: Icon, label, value, iconBg, iconColor }: {
  icon: React.ElementType<{ size?: number; className?: string }>;
  label: string;
  value: string;
  iconBg: string;
  iconColor: string;
}) {
  return (
    <div className="card-elevated p-5 shadow-sm">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">{label}</p>
          <p className="mt-1 text-2xl font-bold tabular-nums text-deep-forest">{value}</p>
        </div>
        <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${iconBg} ${iconColor}`}>
          <Icon size={20} />
        </div>
      </div>
    </div>
  );
}

function QuickStatCard({ icon: Icon, label, value, subtitle }: {
  icon: React.ElementType<{ size?: number; className?: string }>;
  label: string;
  value: string;
  subtitle: string;
}) {
  return (
    <div className="flex items-start justify-between">
      <div>
        <p className="text-xs font-medium uppercase tracking-wider text-slate-500">{label}</p>
        <p className="mt-1 text-2xl font-bold tabular-nums text-deep-forest">{value}</p>
        <p className="mt-1 text-xs text-slate-500">{subtitle}</p>
      </div>
      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-10 text-emerald-800">
        <Icon size={20} />
      </div>
    </div>
  );
}

// Card component (inline to avoid import issues)
function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`rounded-xl border border-slate-200/60 bg-white shadow-sm ${className}`}>{children}</div>;
}
function CardHeader({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={className}>{children}</div>;
}
function CardContent({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={className}>{children}</div>;
}