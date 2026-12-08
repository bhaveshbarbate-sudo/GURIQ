"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { ComingSoon } from "@/components/ui/coming-soon";
import { ErrorState } from "@/components/ui/error-state";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ProgressBar } from "@/components/ui/progress-bar";
import { ProtectedRoute } from "@/components/protected-route";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabPanel } from "@/components/ui/tabs";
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
import { CheckCircle2, Circle, Clock, ListTodo, RefreshCw, Sparkles, MessageCircle, HelpCircle, Map, BarChart3, Trophy, ArrowRight, Sparkles as SparklesIcon, Activity } from "lucide-react";
import Link from "next/link";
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
  const [activeTab, setActiveTab] = useState("active");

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
  const activeMissions = missions?.missions.filter((m) => !m.is_completed) ?? [];
  const availableMissions: MissionResponse[] = []; // Backend doesn't expose available yet
  const completedMissions = missions?.missions.filter((m) => m.is_completed) ?? [];

  const tabData = [
    { id: "active", label: "Active", count: activeMissions.length, icon: <SparklesIcon className="h-4 w-4" /> },
    { id: "available", label: "Available", count: availableMissions.length, icon: <ListTodo className="h-4 w-4" /> },
    { id: "completed", label: "Completed", count: completedMissions.length, icon: <CheckCircle2 className="h-4 w-4" /> },
  ];

  const getMissionsForTab = (tabId: string) => {
    switch (tabId) {
      case "active": return activeMissions;
      case "available": return availableMissions;
      case "completed": return completedMissions;
      default: return [];
    }
  };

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
    <div className="space-y-6 p-6 lg:p-8">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between mb-6">
        <div className="flex items-center gap-4">
          <NovaMascot size="md" variant="focused" />
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-deep-forest sm:text-3xl">Today's missions</h1>
            <p className="text-sm text-slate-500">{missions?.date ? new Date(missions.date).toDateString() : new Date().toDateString()}</p>
          </div>
        </div>
        <Button onClick={handleGenerate} isLoading={generating} leftIcon={<SparklesIcon size={16} />}>
          Generate missions
        </Button>
      </header>

      {/* Daily Progress */}
      <Card className="card-elevated">
        <CardContent className="p-5">
          <ProgressBar value={total > 0 ? (completed / total) * 100 : 0} label="Daily progress" size="lg" color="emerald" />
        </CardContent>
      </Card>

      <Tabs tabs={tabData} activeTab={activeTab} onChange={setActiveTab} variant="default" />

      {getMissionsForTab(activeTab).length > 0 ? (
        <div className="grid gap-4">
          {getMissionsForTab(activeTab).map((mission) => (
            <MissionRow key={mission.id} mission={mission} onUpdate={handleMissionUpdate} />
          ))}
        </div>
      ) : (
        <div className="card text-center py-12 px-6 border-dashed border-slate-200">
          {activeTab === "active" && (
            <>
              <p className="text-xl font-semibold text-deep-forest">No active missions today</p>
              <p className="mt-2 text-sm text-slate-600">Generate missions from your roadmap to get started.</p>
              <Button onClick={handleGenerate} leftIcon={<SparklesIcon size={16} />} className="mt-4">
                Generate missions
              </Button>
            </>
          )}
          {activeTab === "available" && (
            <>
              <p className="text-xl font-semibold text-deep-forest">No available missions</p>
              <p className="mt-2 text-sm text-slate-600">Check back after completing your current missions.</p>
            </>
          )}
          {activeTab === "completed" && (
            <>
              <p className="text-xl font-semibold text-deep-forest">No completed missions yet</p>
              <p className="mt-2 text-sm text-slate-600">Your completed missions will appear here.</p>
            </>
          )}
        </div>
      )}

      {/* Nova Assistance Panel */}
      <Card className="card-elevated bg-emerald-10 border-emerald-20">
        <CardContent className="p-5">
          <div className="flex items-start gap-3 mb-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-emerald-10 text-emerald-800 shrink-0">
              <SparklesIcon size={18} />
            </div>
            <div>
              <p className="font-semibold text-deep-forest">Nova's suggestion</p>
              <p className="text-sm text-slate-600 mt-1">
                {activeTab === "active" && activeMissions.length > 0 ? (
                  <>
                    Focus on <span className="font-medium">"{activeMissions[0].title}"</span> first —
                    it's your highest priority today.
                  </>
                ) : activeTab === "completed" && completedMissions.length > 0 ? (
                  <>
                    Great progress! You've completed {completedMissions.length} mission{completedMissions.length !== 1 ? "s" : ""} today.
                    Ready for the next one?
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

      {/* Quick Actions */}
      <section className="space-y-4">
        <h2 className="text-lg font-semibold text-deep-forest">Quick Actions</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Link href="/roadmap">
            <Button variant="outline" leftIcon={<Map size={16} />} className="w-full justify-start">
              View Roadmap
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
    <Card className={cn(mission.is_completed ? "opacity-80" : "", "border-slate-200/60 rounded-xl p-5 shadow-sm")}>
      <CardContent className="p-0">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex items-start gap-3">
            {mission.is_completed ? (
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
            ) : (
              <Circle className="mt-0.5 h-5 w-5 shrink-0 text-slate-300" />
            )}
            <div>
              <CardTitle className="text-base font-medium">{mission.title}</CardTitle>
              {mission.description && <p className="mt-1 text-sm text-slate-500 line-clamp-2">{mission.description}</p>}
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <Badge variant={mission.is_completed ? "emerald" : "neutral"}>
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
          <div className="mt-4 rounded-xl bg-emerald-10 p-4">
            <div className="mb-2 flex items-center justify-between">
              <h4 className="text-sm font-semibold text-emerald-800">Nova's feedback</h4>
              {typeof evaluation.score === "number" && (
                <Badge variant="emerald">{Math.round(normalizePercent(evaluation.score))}%</Badge>
              )}
            </div>
            {evaluation.feedback && <p className="text-sm text-slate-700">{evaluation.feedback}</p>}
          </div>
        )}
      </CardContent>
    </Card>
  );
}