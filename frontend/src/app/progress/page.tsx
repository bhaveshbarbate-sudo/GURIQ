"use client";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ProgressBar } from "@/components/ui/progress-bar";
import { ProtectedRoute } from "@/components/protected-route";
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
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

export default function ProgressPage() {
  return (
    <ProtectedRoute>
      <Progress />
    </ProtectedRoute>
  );
}

/**
 * Progress / Growth dashboard.
 *
 * All data comes from the authenticated user's own rows in the GURIQ
 * backend:
 *   - GET /api/v1/progress/             -> UserProgressResponse
 *   - GET /api/v1/progress/achievements -> UserAchievementResponse
 *   - GET /api/v1/progress/weekly_reviews -> WeeklyReviewResponse[]
 *
 * The schema's `id` field is null when the user has no row yet; we treat
 * that as "no progress data" and render safe defaults / an empty state
 * rather than fabricate numbers.
 */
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
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, []);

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

  // `progress` and `achievements` are guaranteed non-null here because the
  // loading + error branches above short-circuit, and on success we always
  // set them from the API response (even if `id` is null).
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

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
          Your growth
        </h1>
        <p className="text-sm text-slate-500">
          {hasAnyProgress
            ? "A quiet view of what you&apos;ve built so far."
            : "Your journey starts with the first mission."}
        </p>
      </header>

      <GrowthScoreHero progress={safeProgress} />

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricTile
          icon={TrendingUp}
          label="XP earned"
          value={safeProgress.xp.toLocaleString()}
        />
        <MetricTile
          icon={Sparkles}
          label="Level"
          value={String(safeProgress.level)}
        />
        <MetricTile
          icon={Flame}
          label="Current streak"
          value={`${safeProgress.current_streak} ${safeProgress.current_streak === 1 ? "day" : "days"}`}
          tone={safeProgress.current_streak > 0 ? "amber" : "slate"}
        />
        <MetricTile
          icon={Trophy}
          label="Longest streak"
          value={`${safeProgress.longest_streak} ${safeProgress.longest_streak === 1 ? "day" : "days"}`}
        />
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <AchievementsCard achievements={safeAchievements} />
        <WeeklyReviewsCard reviews={weeklyReviews} />
      </section>
    </div>
  );
}

/**
 * The page's signature element: a big growth-score number surrounded by
 * a circular progress ring. Renders on a light, slightly-elevated
 * surface that uses the same emerald accent as the rest of GURIQ.
 */
function GrowthScoreHero({ progress }: { progress: UserProgressResponse }) {
  const score = normalizePercent(progress.growth_score);
  const radius = 70;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference - (score / 100) * circumference;

  return (
    <Card className="overflow-hidden">
      <CardContent className="flex flex-col items-center gap-6 p-6 sm:flex-row sm:items-center sm:gap-8 sm:p-8">
        <div className="relative flex h-44 w-44 shrink-0 items-center justify-center">
          <svg
            viewBox="0 0 160 160"
            className="absolute inset-0 h-full w-full -rotate-90"
            aria-hidden
          >
            <circle
              cx="80"
              cy="80"
              r={radius}
              fill="none"
              stroke="rgb(226 232 240)"
              strokeWidth="10"
            />
            <circle
              cx="80"
              cy="80"
              r={radius}
              fill="none"
              stroke="rgb(16 185 129)"
              strokeWidth="10"
              strokeLinecap="round"
              strokeDasharray={circumference}
              strokeDashoffset={dashOffset}
              style={{ transition: "stroke-dashoffset 700ms ease-out" }}
            />
          </svg>
          <div className="text-center">
            <p className="font-display text-5xl font-bold tracking-tight text-slate-900">
              {score}
            </p>
            <p className="text-xs uppercase tracking-wider text-slate-500">
              of 100
            </p>
          </div>
        </div>

        <div className="flex-1">
          <p className="text-xs font-medium uppercase tracking-wider text-emerald-700">
            Growth score
          </p>
          <h2 className="mt-1 font-display text-2xl font-semibold text-slate-900">
            {progress.id === null
              ? "Welcome — your score starts at 0."
              : score >= 80
              ? "You&apos;re in the zone."
              : score >= 50
              ? "Steady momentum."
              : score >= 20
              ? "Building the foundation."
              : "Just getting started."}
          </h2>
          <p className="mt-2 max-w-md text-sm leading-relaxed text-slate-600">
            Growth score blends your mission completion, reflections, and
            consistency. It updates as you complete missions and stay on
            streak.
          </p>
          {progress.id !== null && (
            <div className="mt-4">
              <ProgressBar
                value={score}
                max={100}
                color="emerald"
                size="sm"
                showPercentage={false}
                label={`Level ${progress.level}`}
              />
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

function MetricTile({
  icon: Icon,
  label,
  value,
  tone = "slate",
}: {
  icon: React.ElementType;
  label: string;
  value: string;
  tone?: "slate" | "amber";
}) {
  const toneClass =
    tone === "amber"
      ? "bg-amber-50 text-amber-700"
      : "bg-emerald-50 text-emerald-700";
  return (
    <Card>
      <CardContent className="flex items-start justify-between p-5">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
            {label}
          </p>
          <p className="mt-1 font-display text-2xl font-semibold text-slate-900">
            {value}
          </p>
        </div>
        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${toneClass}`}
        >
          <Icon size={18} />
        </div>
      </CardContent>
    </Card>
  );
}

function AchievementsCard({ achievements }: { achievements: UserAchievementResponse }) {
  const entries = Object.entries(achievements.unlocked ?? {});
  const hasAchievements = entries.length > 0;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Award size={16} className="text-emerald-600" />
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
                  <p className="truncate text-sm font-medium text-slate-900">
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
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <CalendarRange size={16} className="text-emerald-600" />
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
                  className="rounded-xl border border-slate-100 bg-slate-50/50 p-4"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-slate-900">
                        Week of {formatDate(review.week_start_date)}
                      </p>
                      <p className="mt-0.5 text-xs text-slate-500">
                        {review.completed_count} of {review.attempt_count}{" "}
                        missions completed · +{review.xp_gained} XP
                      </p>
                    </div>
                    <div className="flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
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
                      color="emerald"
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

/**
 * Turns an achievement key like "first_mission_completed" into
 * "First mission completed" for display. Keeps the raw key as a
 * secondary line for traceability.
 */
function humanizeAchievementKey(key: string): string {
  return key
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}
