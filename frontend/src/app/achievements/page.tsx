"use client";

import { ProtectedRoute } from "@/components/protected-route";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ErrorState } from "@/components/ui/error-state";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ComingSoon } from "@/components/ui/coming-soon";
import { NovaMascot } from "@/components/nova-mascot";
import { getUserAchievements } from "@/lib/api";
import { UserAchievementResponse } from "@/lib/types";
import { Award, ArrowRight } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

export default function AchievementsPage() {
  return (
    <ProtectedRoute>
      <Achievements />
    </ProtectedRoute>
  );
}

function Achievements() {
  const [achievements, setAchievements] = useState<UserAchievementResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getUserAchievements();
      setAchievements(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load achievements.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // Initial data fetch on mount is the standard React pattern for client components.
    // The load function calls setState, but this is intentional for one-time data loading.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, [load]);

  if (loading) {
    return (
      <div className="min-h-[calc(100vh-288px)] flex items-center justify-center bg-mist">
        <LoadingSpinner size="lg" label="Loading achievements…" />
      </div>
    );
  }

  if (error) {
    return <ErrorState title="Achievements unavailable" message={error} onRetry={load} />;
  }

  const unlockedCount = Object.keys(achievements?.unlocked ?? {}).length;

  return (
    <div className="min-h-[calc(100vh-288px)] bg-mist p-6 space-y-8">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-4xl font-bold tracking-tight text-deep-forest sm:text-5xl">
            Achievements
          </h1>
          <p className="text-sm text-slate-500">Your earned recognition and milestones</p>
        </div>
        <Link
          href="/profile"
          className="inline-flex items-center gap-2 rounded-xl px-5 py-2.5 text-sm font-medium text-primary bg-primary/10 hover:bg-primary/20 transition-colors"
        >
          <Award size={18} />
          View Profile
          <ArrowRight size={14} className="ml-2" />
        </Link>
      </header>

      {unlockedCount > 0 ? (
        <section>
          <div className="mb-4">
            <h2 className="text-2xl font-semibold text-deep-forest tracking-tight">
              Your Achievements ({unlockedCount})
            </h2>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {Object.entries(achievements?.unlocked ?? {}).map(([key, value]) => (
              <Card key={key} className="overflow-hidden">
                <CardHeader className="flex items-center gap-3">
                  <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
                    <Award size={24} />
                  </div>
                  <div className="flex-1 min-w-0">
                    <CardTitle className="text-lg">
                      {key.replace("_", " ").replace(/\b\w/g, c => c.toUpperCase())}
                    </CardTitle>
                  </div>
                </CardHeader>
                <CardContent>
                  <p className="text-sm text-slate-600 line-clamp-2">{value}</p>
                </CardContent>
              </Card>
            ))}
          </div>
        </section>
      ) : (
        <ComingSoon
          variant="page"
          icon={Award}
          title="Achievements"
          description="Achievements recognize your milestones — completing missions, maintaining streaks, earning XP, and reflecting deeply. Start your journey to unlock your first one."
          features={[
            "Complete missions to earn XP",
            "Maintain daily streaks",
            "Write meaningful reflections",
            "Progress through levels",
          ]}
          actionLabel="Start with missions"
          actionHref="/missions"
        />
      )}
    </div>
  );
}