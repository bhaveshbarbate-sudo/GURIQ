"use client";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ProgressBar } from "@/components/ui/progress-bar";
import { Textarea } from "@/components/ui/textarea";
import {
  advanceOnboarding,
  completeOnboarding,
  getOnboardingState,
  startOnboarding,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { OnboardingStateResponse } from "@/lib/types";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

export default function OnboardingPage() {
  const { status } = useAuth();
  const router = useRouter();
  const [state, setState] = useState<OnboardingStateResponse | null>(null);
  const [uiState, setUiState] = useState<"loading" | "error" | "ready">("loading");
  const [answer, setAnswer] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (status === "unauthenticated") {
      router.push("/login");
      return;
    }
    if (status !== "authenticated") return;

    getOnboardingState()
      .then((data) => {
        if (data.completed) {
          router.push("/dashboard");
          return;
        }
        setState(data);
        setUiState("ready");
      })
      .catch(() => {
        setUiState("error");
      });
  }, [status, router]);

  async function handleStart() {
    setIsSubmitting(true);
    try {
      const data = await startOnboarding();
      setState(data);
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleAdvance() {
    if (!state?.current_step || !answer.trim()) return;
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      const data = await advanceOnboarding({ answer });
      setState(data);
      setAnswer("");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Could not continue.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleComplete() {
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      await completeOnboarding({ confirm: true });
      router.push("/dashboard");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Could not finish onboarding.");
      setIsSubmitting(false);
    }
  }

  if (status === "loading" || uiState === "loading") {
    return (
      <div className="grid min-h-screen place-items-center bg-slate-50/50">
        <LoadingSpinner size="lg" label="Nova is getting ready…" />
      </div>
    );
  }

  if (uiState === "error") {
    return (
      <div className="grid min-h-screen place-items-center bg-slate-50/50 px-4">
        <div className="w-full max-w-md">
          <ErrorState onRetry={() => window.location.reload()} />
        </div>
      </div>
    );
  }

  if (!state?.started) {
    return (
      <main className="grid min-h-screen place-items-center bg-gradient-to-br from-slate-50 to-emerald-50/30 px-4 py-12">
        <Card className="w-full max-w-lg border-white/70 bg-white/90 shadow-xl shadow-slate-200/50">
          <CardHeader>
            <CardTitle>Before we begin</CardTitle>
            <CardDescription>
              Nova will ask a few questions to understand your goals and build your personal roadmap.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button onClick={handleStart} isLoading={isSubmitting} className="w-full">
              Start conversation
            </Button>
          </CardContent>
        </Card>
      </main>
    );
  }

  const progress = state.total_steps
    ? (((state.current_step_index ?? 0) + 1) / state.total_steps) * 100
    : 0;

  return (
    <main className="grid min-h-screen place-items-center bg-gradient-to-br from-slate-50 to-emerald-50/30 px-4 py-12">
      <Card className="w-full max-w-2xl border-white/70 bg-white/90 shadow-xl shadow-slate-200/50">
        <CardHeader>
          <div className="mb-4">
            <ProgressBar value={progress} label="Getting to know you" />
          </div>
          <CardTitle>Nova</CardTitle>
          <CardDescription>Your AI mentor</CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="space-y-3 rounded-xl bg-slate-50/70 p-4">
            {(state.messages ?? []).map((message, idx) => (
              <div
                key={idx}
                className={`text-sm ${
                  message.role === "nova" ? "text-slate-800" : "text-emerald-700"
                }`}
              >
                <span className="font-semibold">{message.role === "nova" ? "Nova: " : "You: "}</span>
                {message.content}
              </div>
            ))}
            {(!state.messages || state.messages.length === 0) && (
              <p className="text-sm text-slate-600">Nova is thinking of the first question…</p>
            )}
          </div>

          {!state.completed ? (
            <div className="space-y-3">
              <Textarea
                label="Your answer"
                placeholder="Share as much or as little as you'd like."
                value={answer}
                onChange={(e) => setAnswer(e.target.value)}
              />
              {errorMessage && <p className="text-sm text-rose-600">{errorMessage}</p>}
              <Button
                onClick={handleAdvance}
                isLoading={isSubmitting}
                disabled={!answer.trim()}
                className="w-full"
              >
                Continue
              </Button>
            </div>
          ) : (
            <div className="space-y-3">
              <p className="text-sm text-slate-600">
                You&apos;re all set. Nova has everything needed to build your roadmap.
              </p>
              {errorMessage && <p className="text-sm text-rose-600">{errorMessage}</p>}
              <Button onClick={handleComplete} isLoading={isSubmitting} className="w-full">
                Go to dashboard
              </Button>
            </div>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
