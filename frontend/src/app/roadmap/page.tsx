"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ProtectedRoute } from "@/components/protected-route";
import * as missionApi from "@/lib/api";
import { RoadmapResponse } from "@/lib/types";
import { Compass, RefreshCw, Sparkles } from "lucide-react";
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
      <div className="space-y-6">
        <header>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Your roadmap</h1>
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
    <div className="space-y-6">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-deep-forest sm:text-3xl">
            Your roadmap
          </h1>
          <p className="text-sm text-slate-green">{roadmap.summary || roadmap.goal || "Built for your goals."}</p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={handleRebuild} isLoading={isRebuilding} leftIcon={<RefreshCw size={16} />}>
            Rebuild
          </Button>
          <Button onClick={handleGenerate} isLoading={isGenerating} leftIcon={<Sparkles size={16} />}>
            New roadmap
          </Button>
        </div>
      </header>

      <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex items-center justify-between">
          <div>
            <p className="text-sm font-medium text-slate-green">Duration</p>
            <p className="text-lg font-semibold text-deep-forest">{roadmap.duration_days} days</p>
          </div>
          <div className="text-right">
            <p className="text-sm font-medium text-slate-green">Created</p>
            <p className="text-lg font-semibold text-deep-forest">
              {roadmap.created_at ? new Date(roadmap.created_at).toLocaleDateString() : "Today"}
            </p>
          </div>
        </div>
      </div>

      <div className="space-y-4">
        {(roadmap.phases ?? []).length === 0 && (
          <EmptyState icon={Compass} title="Roadmap has no phases" description="Check back once Nova adds phases." />
        )}
        {(roadmap.phases ?? []).map((phase, index) => (
          <div
            key={phase.id || index}
            className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="mb-1 flex items-center gap-2">
                  <span className="flex h-6 w-6 items-center justify-center rounded-md bg-guriq text-xs font-bold text-white">
                    {index + 1}
                  </span>
                  <h3 className="text-base font-semibold text-deep-forest">{phase.title}</h3>
                </div>
                {phase.description && <p className="mt-1 text-sm text-slate-green">{phase.description}</p>}
              </div>
              <Badge
                variant={
                  phase.status === "completed"
                    ? "success"
                    : phase.status === "in_progress"
                      ? "default"
                      : "neutral"
                }
              >
                {phase.status?.replace("_", " ") || "Not started"}
              </Badge>
            </div>
            <div className="mt-3 text-xs text-slate-green">
              Duration: {phase.duration_days} days
            </div>
            {/* Backend RoadmapPhaseResponse does not include tasks.
                Task-level detail will be added when backend supports it. */}
          </div>
        ))}
      </div>
    </div>
  );
}
