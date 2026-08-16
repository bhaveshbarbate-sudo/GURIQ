"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ProgressBar } from "@/components/ui/progress-bar";
import { ProtectedRoute } from "@/components/protected-route";
import { generateRoadmap, getRoadmap, rebuildRoadmap } from "@/lib/api";
import { RoadmapResponse } from "@/lib/types";
import { normalizePercent } from "@/lib/utils";
import { CheckCircle2, Circle, Compass, RefreshCw, Sparkles } from "lucide-react";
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
      const data = await getRoadmap();
      setRoadmap(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load roadmap.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleGenerate() {
    setIsGenerating(true);
    setError(null);
    try {
      const data = await generateRoadmap();
      const roadmap =
        data && typeof data === "object" && "roadmap" in data
          ? (data as { roadmap: RoadmapResponse }).roadmap
          : (data as RoadmapResponse);
      setRoadmap(roadmap ?? null);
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
      const data = await rebuildRoadmap({ keep_completed: true });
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
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Your roadmap
          </h1>
          <p className="text-sm text-slate-500">{roadmap.summary || roadmap.goal || "Built for your goals."}</p>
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

      <Card>
        <CardContent className="p-5">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-slate-500">Duration</p>
              <p className="text-lg font-semibold text-slate-900">{roadmap.duration_days} days</p>
            </div>
            <div className="text-right">
              <p className="text-sm font-medium text-slate-500">Created</p>
              <p className="text-lg font-semibold text-slate-900">
                {roadmap.created_at ? new Date(roadmap.created_at).toLocaleDateString() : "Today"}
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="space-y-4">
        {(roadmap.phases ?? []).length === 0 && (
          <EmptyState icon={Compass} title="Roadmap has no phases" description="Check back once Nova adds phases." />
        )}
        {(roadmap.phases ?? []).map((phase, index) => (
          <Card key={phase.id || index}>
            <CardHeader>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="mb-1 flex items-center gap-2">
                    <span className="flex h-6 w-6 items-center justify-center rounded-md bg-emerald-100 text-xs font-bold text-emerald-700">
                      {index + 1}
                    </span>
                    <CardTitle>{phase.title}</CardTitle>
                  </div>
                  {phase.description && <CardDescription>{phase.description}</CardDescription>}
                </div>
                <Badge variant={phase.status === "completed" ? "success" : "neutral"}>
                  {phase.status?.replace("_", " ") || "Not started"}
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="text-xs text-slate-500">Duration: {phase.duration_days} days</div>
              {(phase.tasks ?? []).length > 0 && (
                <div className="space-y-2">
                  {phase.tasks?.map((task: any, tIdx) => (
                    <div
                      key={tIdx}
                      className="flex items-start gap-3 rounded-xl bg-slate-50/70 p-3"
                    >
                      {task.status === "completed" ? (
                        <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-500" />
                      ) : (
                        <Circle className="mt-0.5 h-5 w-5 shrink-0 text-slate-400" />
                      )}
                      <div className="flex-1">
                        <p className={`text-sm font-medium ${task.status === "completed" ? "text-slate-500 line-through" : "text-slate-900"}`}>
                          {task.title}
                        </p>
                        {task.description && <p className="text-xs text-slate-500">{task.description}</p>}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
