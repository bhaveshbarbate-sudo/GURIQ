"use client";

import { useState } from "react";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ErrorState } from "@/components/ui/error-state";
import { Card, CardContent } from "@/components/ui/card";
import { ComingSoon } from "@/components/ui/coming-soon";
import { ArrowRight, BookOpen, ChevronLeft, Play, Clock, ClipboardList } from "lucide-react";
import Link from "next/link";
import { getLesson, getLessonVersion, listExercises } from "@/lib/api";
import { LessonIdentityResponse, LessonVersionResponse, ExerciseIdentityResponse, ExerciseListResponse } from "@/lib/types";

interface LessonPageClientProps {
  initialLesson: LessonIdentityResponse;
  initialVersion: LessonVersionResponse | null;
  initialExercises: ExerciseIdentityResponse[];
}

export function LessonPageClient({ initialLesson, initialVersion, initialExercises }: LessonPageClientProps) {
  const [exercises, setExercises] = useState<ExerciseIdentityResponse[]>(initialExercises);

  return (
    <div className="space-y-8">
      <header className="flex items-center gap-4">
        <Link
          href={`/content/skills/${initialLesson.skill_id}`}
          className="p-2 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-100 transition-colors"
          aria-label="Back to skill"
        >
          <ChevronLeft className="h-5 w-5" />
        </Link>
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-[#101713]">
            {initialLesson.name}
          </h1>
          {initialLesson.description && (
            <p className="mt-2 text-slate-600 max-w-2xl">{initialLesson.description}</p>
          )}
          <div className="mt-3 flex items-center gap-4 text-sm text-slate-600">
            <span className="flex items-center gap-1">
              <ClipboardList className="h-4 w-4" />
              {exercises.length} exercise{exercises.length !== 1 ? "s" : ""}
            </span>
            {initialVersion && (
              <span className="flex items-center gap-1">
                <Clock className="h-4 w-4" />
                v{initialVersion.version}
              </span>
            )}
          </div>
        </div>
      </header>

      <section>
        <h2 className="text-2xl font-semibold text-[#101713] mb-4">Exercises</h2>

        {exercises.length === 0 ? (
          <ComingSoon
            variant="content"
            icon={ClipboardList}
            title={`${initialLesson.name} — Exercises Coming Soon`}
            description="Exercises for this lesson are being developed. They will appear here once available."
            features={[
              "Practice exercises",
              "Automated evaluation",
              "Progress tracking",
            ]}
            actionLabel="Back to lesson"
            actionHref={`/content/skills/${initialLesson.skill_id}`}
          />
        ) : (
          <div className="space-y-4">
            {exercises.map((exercise, index) => (
              <Card key={exercise.id} className="group">
                <CardContent className="flex items-center gap-4 p-5">
                  <div className="flex-shrink-0 flex items-center justify-center h-10 w-10 rounded-xl bg-emerald-50 text-emerald-700">
                    <span className="text-lg font-bold">{index + 1}</span>
                  </div>
                  <div className="flex-1 min-w-0">
                    <Link href={`/content/exercises/${exercise.id}`} className="group">
                      <h3 className="font-medium text-slate-900 group-hover:text-emerald-700 transition-colors">
                        {exercise.name}
                      </h3>
                      {exercise.description && (
                        <p className="mt-1 text-sm text-slate-600 line-clamp-1">
                          {exercise.description}
                        </p>
                      )}
                      {exercise.exercise_type && (
                        <p className="mt-1 text-xs text-slate-400">
                          {exercise.exercise_type.replace("_", " ")}
                        </p>
                      )}
                    </Link>
                  </div>
                  <Link
                    href={`/content/exercises/${exercise.id}`}
                    className="flex-shrink-0 inline-flex items-center gap-1 text-sm font-medium text-emerald-700 hover:underline group-hover:opacity-100 opacity-0 transition-opacity"
                  >
                    Start exercise
                    <Play className="h-4 w-4" />
                  </Link>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}