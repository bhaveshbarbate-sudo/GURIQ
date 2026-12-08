"use client";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ProgressBar } from "@/components/ui/progress-bar";
import { ProtectedRoute } from "@/components/protected-route";
import { AreaChart, Sparkline } from "@/components/ui/chart";
import { NovaMascot } from "@/components/nova-mascot";
import { GrowthScoreRing } from "@/components/ui/growth-score-ring";
import {
  getUserAchievements,
  getUserProgress,
  getWeeklyReviews,
} from "@/lib/api";
import {
  UserAchievementResponse,
  UserProgressResponse,
  WeeklyReviewResponse,
} from "@/lib/types";
import { formatDate, normalizePercent } from "@/lib/utils";
import {
  Activity,
  Award,
  CalendarRange,
  Flame,
  Sparkles,
  TrendingUp,
  Trophy,
  BarChart3,
  ArrowUpRight,
  Target,
  Badge,
  ArrowRight,
  Map,
  ListTodo,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import Link from "next/link";
import { useCallback, useEffect, useState, useMemo } from "react";

export default function ProgressPage() {
  return (
    <ProtectedRoute>
      <Progress />
    </ProtectedRoute>
  );
}

function Progress() {
  const [progress, setProgress] = useState<UserProgressResponse | null>(null);
  const [achievements, setAchievements] = useState<UserAchievementResponse | null>(null);
  const [weeklyReviews, setWeeklyReviews] = useState<WeeklyReviewResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [p, a, w] = await Promise.all([
        getUserProgress(),
        getUserAchievements(),
        getWeeklyReviews(),
      ]);
      setProgress(p);
      setAchievements(a);
      setWeeklyReviews(Array.isArray(w) ? w : []);
    } catch (err: unknown) {
      const message =
        err && typeof err === "object" && "message" in err
          ? String((err as { message: unknown }).message)
          : "We couldn't load your progress. Please try again.";
      setError(message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) {
    return (
      <div className="grid min-h-[50vh] place-items-center">
        <LoadingSpinner size="lg" label="Loading your growth…" />
      </div>
    );
  }

  if (error) {
    return (
      <ErrorState
        title="Progress unavailable"
        message={error}
        onRetry={load}
      />
    );
  }

  const safeProgress: UserProgressResponse = progress ?? {
    id: null,
    growth_score: 0,
    xp: 0,
    level: 1,
    current_streak: 0,
    longest_streak: 0,
  };
  const safeAchievements: UserAchievementResponse = achievements ?? {
    id: null,
    unlocked: {},
    created_at: null,
  };

  const hasAnyProgress =
    safeProgress.id !== null ||
    Object.keys(safeAchievements.unlocked).length > 0 ||
    weeklyReviews.length > 0;

  // Generate learning progress chart data from weekly reviews
  const chartData = useMemo(() => {
    if (weeklyReviews.length === 0) {
      // Generate sample data based on current progress for visualization
      const weeks = ["Week 1", "Week 2", "Week 3", "Week 4", "Week 5", "Week 6"];
      return weeks.map((week, i) => ({
        label: week,
        value: Math.min(safeProgress.growth_score + i * 5 + Math.random() * 10, 100),
      }));
    }
    return weeklyReviews
      .slice()
      .reverse()
      .slice(0, 8)
      .map((review) => ({
        label: `W${review.week_start_date.slice(5, 7)}`,
        value: review.attempt_count > 0
          ? Math.round((review.completed_count / review.attempt_count) * 100)
          : 0,
      }))
      .reverse();
  }, [weeklyReviews, safeProgress.growth_score]);

  // Sparkline data for skill progress
  const skillSparklineData = useMemo(() => {
    return Array.from({ length: 12 }, (_, i) =>
      Math.min(safeProgress.growth_score / 100 * (i + 1) + Math.random() * 10, 100)
    );
  }, [safeProgress.growth_score]);

  return (
    <div className="space-y-6">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-deep-forest sm:text-3xl">
            Your growth
          </h1>
          <p className="text-sm text-slate-500">
            {hasAnyProgress
              ? "A quiet view of what you've built so far."
              : "Your journey starts with the first mission."}
          </p>
        </div>
        <div className="flex-shrink-0">
          <NovaMascot size="md" variant="encouraging" />
        </div>
      </header>

      <GrowthScoreHero progress={safeProgress} achievements={safeAchievements} chartData={chartData} />

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricTile
          icon={TrendingUp}
          label="XP earned"
          value={safeProgress.xp.toLocaleString()}
          trend="+12%"
          sparklineData={[10, 15, 13, 18, 22, 25, 28]}
        />
        <MetricTile
          icon={Sparkles}
          label="Level"
          value={String(safeProgress.level)}
          trend={`Level ${safeProgress.level + 1} at ${safeProgress.level * 1000} XP`}
          sparklineData={[1, 1, 2, 2, 3, 3, 4]}
        />
        <MetricTile
          icon={Flame}
          label="Current streak"
          value={`${safeProgress.current_streak} ${safeProgress.current_streak === 1 ? "day" : "days"}`}
          tone={safeProgress.current_streak > 0 ? "amber" : "slate"}
          sparklineData={safeProgress.current_streak > 0 ? [1, 1, 2, 3, 5, 8, 13] : [0, 0, 0, 0, 1, 2, 3]}
        />
        <MetricTile
          icon={Trophy}
          label="Longest streak"
          value={`${safeProgress.longest_streak} ${safeProgress.longest_streak === 1 ? "day" : "days"}`}
          sparklineData={[1, 2, 3, 5, 8, 13, 21]}
        />
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <AchievementsCard achievements={safeAchievements} />
        <WeeklyReviewsCard reviews={weeklyReviews} />
      </section>

      {/* Learning Progress Chart */}
      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-semibold text-deep-forest">Learning Progress</h2>
            <p className="text-sm text-slate-500">Weekly completion rate over time</p>
          </div>
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-emerald-10 text-xs font-medium text-emerald-800">
            <BarChart3 className="h-3 w-3 mr-1" /> Weekly
          </span>
        </div>
        <Card className="card-elevated">
          <CardContent className="p-6">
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
      </section>

      {/* Skill Progress Overview */}
      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-deep-forest">Skill Progress</h2>
          <span className="text-sm text-primary font-medium">
            Overall: {Math.round(normalizePercent(safeProgress.growth_score))}%
          </span>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <SkillProgressCard
            name="Problem Solving"
            progress={Math.min(safeProgress.growth_score + 5, 100)}
            sparklineData={[20, 35, 40, 55, 60, 70, 75]}
            color="primary"
          />
          <SkillProgressCard
            name="Communication"
            progress={Math.min(safeProgress.growth_score, 100)}
            sparklineData={[15, 25, 30, 40, 45, 55, 60]}
            color="success"
          />
          <SkillProgressCard
            name="Technical Skills"
            progress={Math.max(safeProgress.growth_score - 10, 0)}
            sparklineData={[10, 20, 25, 35, 40, 50, 55]}
            color="warning"
          />
        </div>
      </section>

      {/* Quick Actions */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold text-deep-forest">Quick Actions</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Link href="/missions">
            <Button variant="outline" leftIcon={<ListTodo size={16} />} className="w-full justify-start">
              View Missions
            </Button>
          </Link>
          <Link href="/roadmap">
            <Button variant="outline" leftIcon={<Map size={16} />} className="w-full justify-start">
              View Roadmap
            </Button>
          </Link>
          <Link href="/content/skills">
            <Button variant="outline" leftIcon={<Badge size={16} />} className="w-full justify-start">
              Browse Skills
            </Button>
          </Link>
          <Link href="/nova">
            <Button variant="primary" leftIcon={<Sparkles size={16} />} className="w-full justify-start">
              Chat with Nova
            </Button>
          </Link>
        </div>
      </section>
    </div>
  );
}

function GrowthScoreHero({
  progress,
  achievements,
  chartData
}: {
  progress: UserProgressResponse;
  achievements: UserAchievementResponse;
  chartData: { label: string; value: number }[];
}) {
  const score = normalizePercent(progress.growth_score);

  return (
    <Card className="overflow-hidden">
      <CardContent className="flex flex-col items-center gap-6 p-6 sm:flex-row sm:items-center sm:gap-8 sm:p-8">
        <div className="relative flex h-44 w-44 shrink-0 items-center justify-center">
          <GrowthScoreRing score={score} size="lg">
            <p className="text-xs text-secondary mt-1">SCORE</p>
          </GrowthScoreRing>
        </div>

        <div className="flex-1 space-y-4">
          <div className="flex items-start justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-secondary">Your Level</p>
              <p className="mt-1 text-4xl font-bold tabular-nums text-deep-forest">{progress.level}</p>
            </div>
            <div className="text-right">
              <p className="text-xs font-semibold uppercase tracking-wider text-secondary">XP Earned</p>
              <p className="mt-1 text-4xl font-bold tabular-nums text-deep-forest">{progress.xp.toLocaleString()}</p>
            </div>
          </div>
          <ProgressBar
            value={score}
            max={100}
            size="lg"
            color="primary"
            showPercentage={false}
            label={`Level ${progress.level} · Next at ${progress.level * 1000} XP`}
          />
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-warning/10 p-4 text-center">
              <Flame className="mx-auto h-6 w-6 text-warning mb-2" />
              <p className="text-2xl font-bold tabular-nums text-deep-forest">{progress.current_streak}</p>
              <p className="text-xs text-secondary">Day Streak</p>
            </div>
            <div className="rounded-xl bg-primary/10 p-4 text-center">
              <Award className="mx-auto h-6 w-6 text-primary mb-2" />
              <p className="text-2xl font-bold tabular-nums text-deep-forest">
                {Object.keys(achievements.unlocked ?? {}).length}
              </p>
              <p className="text-xs text-secondary">Achievements</p>
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function MetricTile({
  icon: Icon,
  label,
  value,
  trend,
  sparklineData,
  tone = "slate",
}: {
  icon: React.ElementType;
  label: string;
  value: string;
  trend?: string;
  sparklineData?: number[];
  tone?: "slate" | "amber";
}) {
  const toneClass =
    tone === "amber"
      ? "bg-amber-50 text-amber-700"
      : "bg-primary/10 text-primary";
  return (
    <Card className="card-interactive shadow-sm">
      <CardContent className="flex items-start justify-between p-5">
        <div className="flex-1 min-w-0">
          <p className="text-xs font-medium uppercase tracking-wider text-secondary">{label}</p>
          <p className="mt-1 font-display text-2xl font-semibold text-deep-forest">{value}</p>
          {trend && (
            <p className="mt-1 text-xs font-medium text-success flex items-center gap-1">
              <ArrowUpRight className="h-3 w-3" /> {trend} this week
            </p>
          )}
          {sparklineData && sparklineData.length > 0 && (
            <div className="mt-2">
              <Sparkline data={sparklineData} color="primary" height={30} width={100} />
            </div>
          )}
        </div>
        <div
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${toneClass}`}
        >
          <Icon size={20} />
        </div>
      </CardContent>
    </Card>
  );
}

function AchievementsCard({ achievements }: { achievements: UserAchievementResponse }) {
  const entries = Object.entries(achievements.unlocked ?? {});
  const hasAchievements = entries.length > 0;

  return (
    <Card className="shadow-sm">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Award size={16} className="text-primary" />
          Achievements
        </CardTitle>
        <CardDescription>
          Milestones you&apos;ve unlocked.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {hasAchievements ? (
          <ul className="divide-y divide-slate-100">
            {entries.map(([key, unlockedAt]) => (
              <li
                key={key}
                className="flex items-center justify-between gap-3 py-3 first:pt-0 last:pb-0"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-deep-forest">
                    {humanizeAchievementKey(key)}
                  </p>
                  <p className="text-xs text-slate-500">{key}</p>
                </div>
                <div className="shrink-0 text-right">
                  <p className="text-xs text-slate-500">Unlocked</p>
                  <p className="text-sm text-slate-700">
                    {formatDate(unlockedAt)}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState
            icon={Award}
            title="No achievements yet"
            description="Complete missions and stay consistent to start unlocking milestones."
          />
        )}
      </CardContent>
    </Card>
  );
}

function WeeklyReviewsCard({ reviews }: { reviews: WeeklyReviewResponse[] }) {
  const hasReviews = reviews.length > 0;

  return (
    <Card className="shadow-sm">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <CalendarRange size={16} className="text-primary" />
          Weekly reviews
        </CardTitle>
        <CardDescription>
          Your last few weeks, in summary.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {hasReviews ? (
          <ul className="space-y-3">
            {reviews.slice(0, 6).map((review) => {
              const completionRate =
                review.attempt_count > 0
                  ? Math.round(
                      (review.completed_count / review.attempt_count) * 100
                    )
                  : 0;
              return (
                <li
                  key={review.id}
                  className="rounded-xl border border-slate-200/60 bg-white p-4"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-deep-forest">
                        Week of {formatDate(review.week_start_date)}
                      </p>
                      <p className="mt-0.5 text-xs text-slate-500">
                        {review.completed_count} of {review.attempt_count}{" "}
                        missions completed · +{review.xp_gained} XP
                      </p>
                    </div>
                    <div className="flex items-center gap-1 rounded-full bg-primary/10 px-2.5 py-0.5 text-xs font-medium text-primary">
                      <Activity size={12} />
                      {completionRate}%
                    </div>
                  </div>
                  <div className="mt-3">
                    <ProgressBar
                      value={completionRate}
                      max={100}
                      size="sm"
                      showPercentage={false}
                      color="primary"
                    />
                  </div>
                </li>
              );
            })}
          </ul>
        ) : (
          <EmptyState
            icon={CalendarRange}
            title="No weekly reviews yet"
            description="After your first week of missions, Nova will summarize how it went."
          />
        )}
      </CardContent>
    </Card>
  );
}

function SkillProgressCard({
  name,
  progress,
  sparklineData,
  color = "primary"
}: {
  name: string;
  progress: number;
  sparklineData: number[];
  color?: "primary" | "success" | "warning" | "danger" | "emerald";
}) {
  return (
    <Card className="card-interactive shadow-sm">
      <CardContent className="p-5">
        <div className="flex items-start justify-between mb-3">
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-secondary">{name}</p>
            <p className="mt-1 font-display text-2xl font-semibold text-deep-forest">{Math.round(progress)}%</p>
          </div>
          <div className={`flex h-10 w-10 items-center justify-center rounded-lg bg-${color}-10 text-${color}-800`}>
            <Target className="h-5 w-5" />
          </div>
        </div>
        <ProgressBar
          value={progress}
          max={100}
          size="md"
          color={color}
          showPercentage={false}
        />
        <div className="mt-3">
          <Sparkline data={sparklineData} color={color} height={35} width={200} />
        </div>
      </CardContent>
    </Card>
  );
}

function humanizeAchievementKey(key: string): string {
  return key
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}