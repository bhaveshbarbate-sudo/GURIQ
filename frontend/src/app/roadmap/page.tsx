"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ProtectedRoute } from "@/components/protected-route";
import { PhaseBadge } from "@/components/ui/phase-badge";
import { NovaMascot } from "@/components/nova-mascot";
import * as missionApi from "@/lib/api";
import { RoadmapResponse } from "@/lib/types";
import { Compass, RefreshCw, Sparkles, Map, ListTodo, BarChart3, Trophy, Sparkles as SparklesIcon, ArrowRight, Activity } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

export default function RoadmapPage() {
  return (
    <ProtectedRoute>
      <Roadmap />
    </ProtectedRoute>
  );
}

function Roadmap() {
  const [roadmap, setRoadmap] = useState<RoadmapResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isRebuilding, setIsRebuilding] = useState(false);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const data = await missionApi.getRoadmap();
      setRoadmap(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load roadmap.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, []);

  async function handleGenerate() {
    setIsGenerating(true);
    setError(null);
    try {
      const data = await missionApi.generateRoadmap();
      const roadmap =
        data && typeof data === "object" && "roadmap" in data
          ? (data as { roadmap: RoadmapResponse }).roadmap
          : (data as RoadmapResponse);
      setRoadmap(roadmap ?? null);
      // After generating a new roadmap, also try to generate missions
      await missionApi.createMission().catch(() => null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate roadmap.");
    } finally {
      setIsGenerating(false);
    }
  }

  async function handleRebuild() {
    setIsRebuilding(true);
    setError(null);
    try {
      const data = await missionApi.rebuildRoadmap({ reason: "Manual rebuild from roadmap page" });
      const roadmap =
        data && typeof data === "object" && "roadmap" in data
          ? (data as { roadmap: RoadmapResponse }).roadmap
          : (data as unknown as RoadmapResponse);
      setRoadmap(roadmap ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not rebuild roadmap.");
    } finally {
      setIsRebuilding(false);
    }
  }

  if (loading) {
    return (
      <div className="grid min-h-[50vh] place-items-center">
        <LoadingSpinner size="lg" label="Loading your roadmap…" />
      </div>
    );
  }

  if (error && !roadmap) {
    return (
      <EmptyState
        icon={Compass}
        title="No roadmap yet"
        description={error}
        actionLabel="Create roadmap"
        onAction={handleGenerate}
      />
    );
  }

  if (!roadmap) {
    return (
      <div className="space-y-6 p-6 lg:p-8">
        <header>
          <h1 className="text-2xl font-bold tracking-tight text-deep-forest sm:text-3xl">
            Your roadmap
          </h1>
          <p className="text-sm text-slate-500">A personalized plan built by Nova.</p>
        </header>
        <EmptyState
          icon={Compass}
          title="No roadmap yet"
          description="Generate your first roadmap to see your path forward."
          actionLabel="Create roadmap"
          onAction={handleGenerate}
        />
      </div>
    );
  }

  return (
    <div className="space-y-6 p-6 lg:p-8">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between mb-6">
        <div className="flex items-center gap-4">
          <NovaMascot size="md" variant="focused" />
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-deep-forest sm:text-3xl">
              Your roadmap
            </h1>
            <p className="text-sm text-slate-500">{roadmap.summary || roadmap.goal || "Built for your goals."}</p>
          </div>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={handleRebuild} isLoading={isRebuilding} leftIcon={<RefreshCw size={16} />}>
            Rebuild
          </Button>
          <Button onClick={handleGenerate} isLoading={isGenerating} leftIcon={<SparklesIcon size={16} />}>
            New roadmap
          </Button>
        </div>
      </header>

      {/* Roadmap Info Card */}
      <Card className="card-elevated">
        <CardContent className="p-6">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-slate-500">Duration</p>
              <p className="text-lg font-semibold text-deep-forest">{roadmap.duration_days} days</p>
            </div>
            <div className="text-right">
              <p className="text-sm font-medium text-slate-500">Created</p>
              <p className="text-lg font-semibold text-deep-forest">
                {roadmap.created_at ? new Date(roadmap.created_at).toLocaleDateString() : "Today"}
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Phases */}
      <div className="space-y-4">
        {(roadmap.phases ?? []).length === 0 && (
          <EmptyState icon={Compass} title="Roadmap has no phases" description="Check back once Nova adds phases." />
        )}
        {(roadmap.phases ?? []).map((phase, index) => (
          <Card key={phase.id || index} className="card-elevated">
            <CardContent className="p-6">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="mb-1 flex items-center gap-2">
                    <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white text-emerald-800 border border-emerald-200 text-sm font-bold">
                      {index + 1}
                    </span>
                    <h3 className="text-base font-semibold text-deep-forest">{phase.title}</h3>
                  </div>
                  {phase.description && <p className="mt-1 text-sm text-slate-500">{phase.description}</p>}
                </div>
                <PhaseBadge status={phase.status || "not_started"} />
              </div>
              <div className="mt-3 text-xs text-slate-500">
                Duration: {phase.duration_days} days
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Quick Actions */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold text-deep-forest">Quick Actions</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Link href="/missions">
            <Button variant="outline" leftIcon={<ListTodo size={16} />} className="w-full justify-start">
              View Missions
            </Button>
          </Link>
          <Link href="/progress">
            <Button variant="outline" leftIcon={<BarChart3 size={16} />} className="w-full justify-start">
              View Progress
            </Button>
          </Link>
          <Link href="/content/skills">
            <Button variant="outline" leftIcon={<Trophy size={16} />} className="w-full justify-start">
              Browse Skills
            </Button>
          </Link>
          <Link href="/nova">
            <Button variant="primary" leftIcon={<SparklesIcon size={16} />} className="w-full justify-start">
              Chat with Nova
            </Button>
          </Link>
        </div>
      </section>
    </div>
  );
}

// Card component (inline)
function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`rounded-xl border border-slate-200/60 bg-white shadow-sm ${className}`}>{children}</div>;
}
function CardHeader({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={className}>{children}</div>;
}
function CardContent({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={className}>{children}</div>;
}