"use client";

import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ErrorState } from "@/components/ui/error-state";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { ChevronLeft, CheckCircle, AlertCircle, Clock, Play, ArrowRight, Zap } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { getExercise, getExerciseVersion, submitExercise } from "@/lib/api";
import { ExerciseIdentityResponse, ExerciseVersionResponse, ExerciseSubmitRequest, ExerciseSubmitResponse } from "@/lib/types";
import { useState, FormEvent } from "react";

interface ExercisePageProps {
  params: Promise<{ id: string }>;
}

export default async function ExercisePage({ params }: ExercisePageProps) {
  const resolvedParams = await params;
  const exerciseId = Number(resolvedParams.id);

  let exercise: ExerciseIdentityResponse | null = null;
  let exerciseVersion: ExerciseVersionResponse | null = null;

  try {
    const [exerciseData, versionData] = await Promise.all([
      getExercise(exerciseId),
      getExerciseVersion(exerciseId),
    ]);
    exercise = exerciseData;
    exerciseVersion = versionData;
  } catch {
    notFound();
  }

  if (!exercise) notFound();

  return (
    <ExercisePageClient
      initialExercise={exercise}
      initialVersion={exerciseVersion}
    />
  );
}

function ExercisePageClient({
  initialExercise,
  initialVersion,
}: {
  initialExercise: ExerciseIdentityResponse;
  initialVersion: ExerciseVersionResponse | null;
}) {
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [result, setResult] = useState<ExerciseSubmitResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [formData, setFormData] = useState<Record<string, unknown>>({});

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!initialVersion) return;

    setSubmitting(true);
    setError(null);

    try {
      const body: ExerciseSubmitRequest = {
        attempt_content: formData,
        version: initialVersion.version,
      };
      const response = await submitExercise(initialExercise.id, body);
      setResult(response);
      setSubmitted(true);
    } catch (err: unknown) {
      const apiError = err as { status?: number; message?: string; detail?: unknown };
      if (apiError.status === 409) {
        setError("Exercise version mismatch. Please refresh and try again.");
      } else {
        setError(apiError.message || "Submission failed. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  function handleInputChange(field: string, value: string) {
    setFormData((prev) => ({ ...prev, [field]: value }));
  }

  if (submitted && result) {
    const isSuccess = (result.score ?? 0) >= 0.7; // Threshold for "passing"
    return (
      <div className="space-y-8">
        <header className="flex items-center gap-4">
          <Link
            href={`/content/lessons/${initialExercise.lesson_id}`}
            className="p-2 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-100 transition-colors"
            aria-label="Back to lesson"
          >
            <ChevronLeft className="h-5 w-5" />
          </Link>
          <div>
            <h1 className="text-3xl font-bold tracking-tight text-[#101713]">
              {initialExercise.name}
            </h1>
          </div>
        </header>

        <Card className={isSuccess ? "border-emerald-200 bg-emerald-50/30" : "border-rose-200 bg-rose-50/30"}>
          <CardContent className="pt-6">
            <div className="text-center">
              <div className="inline-flex items-center justify-center h-16 w-16 rounded-full mb-4"
                style={{ backgroundColor: isSuccess ? "rgb(16 185 129 / 0.1)" : "rgb(244 63 94 / 0.1)" }}>
                {isSuccess ? (
                  <CheckCircle className="h-8 w-8 text-emerald-600" />
                ) : (
                  <AlertCircle className="h-8 w-8 text-rose-600" />
                )}
              </div>
              <h2 className="text-2xl font-bold text-[#101713]">
                {isSuccess ? "Exercise Submitted!" : "Needs Improvement"}
              </h2>
              <p className="mt-2 text-slate-600 max-w-md mx-auto">
                {isSuccess
                  ? "Great work! Your submission has been recorded."
                  : "Keep practicing — you can try again to improve your score."}
              </p>

              <div className="mt-6 grid gap-4 sm:grid-cols-2 max-w-md mx-auto">
                <div className="rounded-xl p-4 bg-white border border-slate-100">
                  <p className="text-xs text-slate-500 font-medium">Score</p>
                  <p className="text-3xl font-bold text-[#101713]">
                    {result.score !== null && result.score !== undefined
                      ? `${Math.round(result.score * 100)}%`
                      : "—"}
                  </p>
                </div>
                <div className="rounded-xl p-4 bg-white border border-slate-100">
                  <p className="text-xs text-slate-500 font-medium">Submitted</p>
                  <p className="text-sm font-medium text-[#101713]">
                    {new Date(result.submitted_at).toLocaleString()}
                  </p>
                </div>
              </div>

              {result.feedback && (
                <div className="mt-6 p-4 rounded-xl bg-white border border-slate-100 text-left">
                  <p className="text-xs text-slate-500 font-medium mb-2">Feedback</p>
                  <p className="text-sm text-slate-700">{result.feedback}</p>
                </div>
              )}

              <div className="mt-6 flex gap-3 justify-center">
                <Link href="/content/evidence">
                  <Button variant="outline" leftIcon={<ArrowRight className="h-4 w-4" />}>
                    View Evidence
                  </Button>
                </Link>
                <Link href={`/content/lessons/${initialExercise.lesson_id}`}>
                  <Button variant="secondary">
                    Back to Lesson
                  </Button>
                </Link>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    );
  }

  // Exercise form
  return (
    <div className="space-y-8">
      {/* Header */}
      <header className="flex items-center gap-4">
        <Link
          href={`/content/lessons/${initialExercise.lesson_id}`}
          className="p-2 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-100 transition-colors"
          aria-label="Back to lesson"
        >
          <ChevronLeft className="h-5 w-5" />
        </Link>
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-[#101713]">
            {initialExercise.name}
          </h1>
          {initialExercise.description && (
            <p className="mt-2 text-slate-600 max-w-2xl">{initialExercise.description}</p>
          )}
        </div>
      </header>

      {/* Exercise meta */}
      <div className="flex items-center gap-6 text-sm text-slate-600">
        {initialVersion && (
          <>
            <span className="flex items-center gap-1">
              <Clock className="h-4 w-4" />
              v{initialVersion.version}
            </span>
            {initialExercise.exercise_type && (
              <span className="flex items-center gap-1">
                <Zap className="h-4 w-4" />
                {initialExercise.exercise_type.replace("_", " ")}
              </span>
            )}
            {initialExercise.max_attempts && (
              <span className="flex items-center gap-1">
                <Play className="h-4 w-4" />
                Max {initialExercise.max_attempts} attempt{initialExercise.max_attempts !== 1 ? "s" : ""}
              </span>
            )}
          </>
        )}
      </div>

      {/* Instructions */}
      {initialVersion?.instructions && (
        <Card className="border-emerald-100 bg-emerald-50/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Play className="h-5 w-5 text-emerald-600" />
              Instructions
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="prose prose-sm max-w-none text-slate-700 whitespace-pre-wrap">
              {initialVersion.instructions}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Expected format hint */}
      {initialVersion?.expected_format && (
        <Card className="border-slate-100 bg-slate-50/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Play className="h-5 w-5 text-slate-500" />
              Expected Format
            </CardTitle>
          </CardHeader>
          <CardContent>
            <pre className="rounded-lg bg-slate-100 p-4 text-sm text-slate-700 overflow-auto">
              {JSON.stringify(initialVersion.expected_format, null, 2)}
            </pre>
            <p className="mt-2 text-xs text-slate-500">
              Match this structure in your submission.
            </p>
          </CardContent>
        </Card>
      )}

      {/* Submission Form */}
      <Card>
        <CardHeader>
          <CardTitle>Your Submission</CardTitle>
          <CardDescription>
            Fill in the fields below. Your data will be validated against the expected format.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            {error && (
              <div className="rounded-lg bg-rose-50 border border-rose-200 p-4 text-sm text-rose-700">
                {error}
              </div>
            )}

            {/* Dynamic form fields based on expected_format */}
            {initialVersion?.expected_format ? (
              renderFormFields(initialVersion.expected_format as Record<string, unknown>, "", handleInputChange)
            ) : (
              <div className="rounded-lg border border-slate-200 p-4">
                <textarea
                  name="content"
                  className="w-full min-h-[200px] rounded-lg border border-slate-200 p-4 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500"
                  placeholder="Enter your response here..."
                  onChange={(e) => handleInputChange("content", e.target.value)}
                  required
                />
              </div>
            )}

            <Button
              type="submit"
              size="lg"
              className="w-full"
              isLoading={submitting}
              leftIcon={<Zap className="h-4 w-4" />}
            >
              Submit Exercise
            </Button>

            <p className="text-center text-xs text-slate-500">
              Your submission will be evaluated automatically. Results appear immediately.
            </p>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

// Helper to render form fields dynamically based on expected_format schema
function renderFormFields(
  schema: Record<string, unknown>,
  prefix: string,
  onChange: (field: string, value: string) => void
) {
  const fields: React.ReactNode[] = [];

  for (const [key, value] of Object.entries(schema)) {
    const fieldName = prefix ? `${prefix}.${key}` : key;

    if (value === null || value === undefined) {
      fields.push(
        <div key={fieldName} className="space-y-1">
          <label className="block text-sm font-medium text-slate-700 capitalize">
            {key.replace(/_/g, " ")}
          </label>
          <input
            type="text"
            name={fieldName}
            className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500"
            onChange={(e) => onChange(fieldName, e.target.value)}
          />
        </div>
      );
    } else if (typeof value === "object" && !Array.isArray(value)) {
      // Nested object
      fields.push(
        <div key={fieldName} className="rounded-lg border border-slate-200 p-4 space-y-3">
          <h4 className="text-sm font-medium text-slate-700 capitalize border-b pb-2">
            {key.replace(/_/g, " ")}
          </h4>
          {renderFormFields(value as Record<string, unknown>, fieldName, onChange)}
        </div>
      );
    } else if (Array.isArray(value)) {
      // Array - simple text input for now
      fields.push(
        <div key={fieldName} className="space-y-1">
          <label className="block text-sm font-medium text-slate-700 capitalize">
            {key.replace(/_/g, " ")} (JSON array)
          </label>
          <textarea
            name={fieldName}
            className="w-full min-h-[100px] rounded-lg border border-slate-200 px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500"
            placeholder={JSON.stringify(value, null, 2)}
            onChange={(e) => onChange(fieldName, e.target.value)}
          />
        </div>
      );
    } else {
      // Primitive value
      const inputType = typeof value === "number" ? "number" : "text";
      fields.push(
        <div key={fieldName} className="space-y-1">
          <label className="block text-sm font-medium text-slate-700 capitalize">
            {key.replace(/_/g, " ")} ({typeof value})
          </label>
          <input
            type={inputType}
            name={fieldName}
            className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500"
            onChange={(e) => onChange(fieldName, e.target.value)}
          />
        </div>
      );
    }
  }

  return <div className="space-y-4">{fields}</div>;
}