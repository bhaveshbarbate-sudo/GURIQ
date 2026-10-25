"use client";

import { ProtectedRoute } from "@/components/protected-route";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ErrorState } from "@/components/ui/error-state";
import { getUserAchievements } from "@/lib/api";
import { UserAchievementResponse } from "@/lib/types";
import { Award, ArrowRight } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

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

  async function load() {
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
  }

  useEffect(() => {
    load();
  }, []);

  if (loading) {
    return (
      <div className="min-h-[calc(100vh-288px)] flex items-center justify-center bg-[#F4F6F2]">
        <LoadingSpinner size="lg" label="Loading achievements…" />
      </div>
    );
  }

  if (error) {
    return <ErrorState title="Achievements unavailable" message={error} onRetry={load} />;
  }

  const unlockedCount = Object.keys(achievements?.unlocked ?? {}).length;

  return (
    <div className="min-h-[calc(100vh-288px)] bg-[#F4F6F2] p-6 space-y-8">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-4xl font-bold tracking-tight text-[#101713] sm:text-5xl">
            Achievements
          </h1>
          <p className="text-sm text-[#101713]/60">Your earned recognition and milestones</p>
        </div>
        <Link
          href="/profile"
          className="inline-flex items-center gap-2 rounded-xl px-5 py-2.5 text-sm font-medium text-[#087A63] bg-[#087A63]/10 hover:bg-[#087A63]/20 transition-colors"
        >
          <Award size={18} />
          View Profile
          <ArrowRight size={14} className="ml-2" />
        </Link>
      </header>

      {unlockedCount > 0 ? (
        <section>
          <div className="mb-4">
            <h2 className="text-2xl font-semibold text-[#101713] tracking-tight">
              Your Achievements ({unlockedCount})
            </h2>
          </div>
          <div className="grid gap-4">
            {Object.entries(achievements?.unlocked ?? {}).map(([key, value]) => (
              <div key={key} className="rounded-xl bg-white border border-[#101713]/10 p-4">
                <div className="flex items-start gap-4">
                  <div className="flex-shrink-0">
                    <Award size={24} className="text-emerald-600" />
                  </div>
                  <div>
                    <h3 className="text-lg font-semibold text-[#101713] mb-1">
                      {key.replace("_", " ").replace(/\b\w/g, c => c.toUpperCase())}
                    </h3>
                    <p className="text-sm text-[#101713]/60 line-clamp-2">
                      {value}
                    </p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>
      ) : (
        <section aria-label="No achievements yet" className="qm-surface">
          <div className="flex flex-col items-center justify-center gap-4 px-6 py-12 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-full bg-mist">
              <Award size={24} className="text-guriq" />
            </div>
            <div className="space-y-2">
              <h2 className="font-display text-lg font-semibold text-slate-900">
                No achievements yet
              </h2>
              <p className="text-sm text-slate-500">
                Complete missions, earn XP, and reflect deeply to unlock achievements
                that recognize your growth journey.
              </p>
            </div>
            <Link
              href="/missions"
              className="inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium text-[#087A63] bg-[#087A63]/10 hover:bg-[#087A63]/20"
            >
              Start with Missions
              <ArrowRight size={14} className="ml-2" />
            </Link>
          </div>
        </section>
      )}
    </div>
  );
}