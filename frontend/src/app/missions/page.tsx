"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardTitle } from "@/components/ui/card";
import { ComingSoon } from "@/components/ui/coming-soon";
import { ErrorState } from "@/components/ui/error-state";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ProgressBar } from "@/components/ui/progress-bar";
import { ProtectedRoute } from "@/components/protected-route";
import { Textarea } from "@/components/ui/textarea";
import { NovaMascot } from "@/components/nova-mascot";
import {
  completeMission,
  createMission,
  getEvaluationAttempt,
  getTodaysMissions,
  reflectOnMission,
} from "@/lib/api";
import {
  EvaluationResponse,
  MissionCompleteResponse,
  MissionReflectionResponse,
  MissionResponse,
  MissionsTodayResponse,
} from "@/lib/types";
import { normalizePercent } from "@/lib/utils";
import { CheckCircle2, Circle, Clock, ListTodo, RefreshCw, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";

export default function MissionsPage() {
  return (
    <ProtectedRoute>
      <Missions />
    </ProtectedRoute>
  );
}

function Missions() {
  const [missions, setMissions] = useState<MissionsTodayResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const data = await getTodaysMissions();
      setMissions(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load missions.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, []);

  async function handleGenerate() {
    setGenerating(true);
    setError(null);
    try {
      // Backend POST /missions requires an empty body {}
      await createMission();
      // Refresh from the backend instead of trusting the mutation response shape.
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate missions.");
    } finally {
      setGenerating(false);
    }
  }

  function handleMissionUpdate(mission: MissionResponse) {
    setMissions((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        missions: prev.missions.map((m) => (m.id === mission.id ? mission : m)),
      };
    });
  }

  const completed = missions?.missions.filter((m) => m.is_completed).length ?? 0;
  const total = missions?.missions.length ?? 0;

  if (loading) {
    return (
      <div className="grid min-h-[50vh] place-items-center">
        <LoadingSpinner size="lg" label="Loading today's missions…" />
      </div>
    );
  }

  if (error && !missions) {
    return <ErrorState title="Missions unavailable" message={error} onRetry={load} />;
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-4">
          <NovaMascot size="md" variant="focused" />
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-deep-forest sm:text-3xl">Today&apos;s missions</h1>
            <p className="text-sm text-slate-500">{missions?.date ? new Date(missions.date).toDateString() : new Date().toDateString()}</p>
          </div>
        </div>
        <Button onClick={handleGenerate} isLoading={generating} leftIcon={<Sparkles size={16} />}>
          Generate missions
        </Button>
      </header>

      <Card>
        <CardContent className="p-5">
          <ProgressBar value={total > 0 ? (completed / total) * 100 : 0} label="Daily progress" />
        </CardContent>
      </Card>

      {missions && missions.missions.length > 0 ? (
        <div className="grid gap-4">
          {missions.missions.map((mission) => (
            <MissionRow key={mission.id} mission={mission} onUpdate={handleMissionUpdate} />
          ))}
        </div>
      ) : (
        <ComingSoon
          variant="feature"
          icon={ListTodo}
          title="Today's Missions"
          description="Nova generates personalized daily missions based on your active roadmap. Complete onboarding and generate a roadmap first to unlock missions."
          features={[
            "Requires completed onboarding",
            "Requires an active roadmap",
            "Generate missions to begin",
          ]}
          actionLabel="Go to onboarding"
          actionHref="/onboarding"
        />
      )}
    </div>
  );
}

function MissionRow({
  mission,
  onUpdate,
}: {
  mission: MissionResponse;
  onUpdate: (mission: MissionResponse) => void;
}) {
  const [isCompleting, setIsCompleting] = useState(false);
  const [isReflecting, setIsReflecting] = useState(false);
  const [reflection, setReflection] = useState("");
  const [showReflection, setShowReflection] = useState(false);
  const [evaluation, setEvaluation] = useState<EvaluationResponse | null>(null);
  const [showEvaluation, setShowEvaluation] = useState(false);

  async function handleComplete() {
    setIsCompleting(true);
    try {
      const response: MissionCompleteResponse = await completeMission(mission.id);
      onUpdate(response.mission);
      if (response.attempt?.id) {
        await fetchEvaluation(response.attempt.id.toString());
      }
    } catch (err) {
      console.error(err);
    } finally {
      setIsCompleting(false);
    }
  }

  async function fetchEvaluation(attemptId: string) {
    try {
      const data = await getEvaluationAttempt(attemptId);
      if ("evaluations" in data && data.evaluations.length > 0) {
        setEvaluation(data.evaluations[0]);
        setShowEvaluation(true);
      }
    } catch {
      // Evaluations are optional; don't block completion.
    }
  }

  async function handleReflect() {
    if (!reflection.trim()) return;
    setIsReflecting(true);
    try {
      const response: MissionReflectionResponse = await reflectOnMission(mission.id, reflection);
      setReflection("");
      setShowReflection(false);
      if (response.reflection?.attempt_id) {
        await fetchEvaluation(response.reflection.attempt_id.toString());
      }
    } finally {
      setIsReflecting(false);
    }
  }

  return (
    <Card className={mission.is_completed ? "opacity-80" : ""}>
      <CardContent className="p-5">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex items-start gap-3">
            {mission.is_completed ? (
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-guriq" />
            ) : (
              <Circle className="mt-0.5 h-5 w-5 shrink-0 text-slate-400" />
            )}
            <div>
              <CardTitle className="text-base font-medium">{mission.title}</CardTitle>
              {mission.description && <p className="mt-1 text-sm text-slate-500">{mission.description}</p>}
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <Badge variant={mission.is_completed ? "success" : "neutral"}>
                  {mission.is_completed ? "completed" : "pending"}
                </Badge>
                <span className="inline-flex items-center gap-1 text-xs text-slate-500">
                  <Clock size={12} /> {mission.difficulty}
                </span>
              </div>
            </div>
          </div>

          <div className="flex shrink-0 gap-2">
            {!mission.is_completed && (
              <Button
                size="sm"
                onClick={() => setShowReflection((s) => !s)}
                variant="outline"
                leftIcon={<RefreshCw size={14} />}
              >
                Reflect
              </Button>
            )}
            <Button
              size="sm"
              onClick={handleComplete}
              isLoading={isCompleting}
              disabled={mission.is_completed}
              leftIcon={<CheckCircle2 size={14} />}
            >
              {mission.is_completed ? "Done" : "Complete"}
            </Button>
          </div>
        </div>

        {showReflection && !mission.is_completed && (
          <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
            <Textarea
              label="How did it go?"
              placeholder="What did you learn? What felt hard?"
              value={reflection}
              onChange={(e) => setReflection(e.target.value)}
            />
            <div className="flex justify-end gap-2">
              <Button size="sm" variant="ghost" onClick={() => setShowReflection(false)}>
                Cancel
              </Button>
              <Button size="sm" onClick={handleReflect} isLoading={isReflecting} disabled={!reflection.trim()}>
                Submit reflection
              </Button>
            </div>
          </div>
        )}

        {showEvaluation && evaluation && (
          <div className="mt-4 rounded-xl bg-guriq/10 p-4">
            <div className="mb-2 flex items-center justify-between">
              <h4 className="text-sm font-semibold text-guriq">Nova&apos;s feedback</h4>
              {typeof evaluation.score === "number" && (
                <Badge variant="success">{Math.round(normalizePercent(evaluation.score))}%</Badge>
              )}
            </div>
            {evaluation.feedback && <p className="text-sm text-slate-700">{evaluation.feedback}</p>}
          </div>
        )}
      </CardContent>
    </Card>
  );
}