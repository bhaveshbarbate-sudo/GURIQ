import { notFound } from "next/navigation";
import { getExercise, getExerciseVersion } from "@/lib/api";
import { ExerciseIdentityResponse, ExerciseVersionResponse } from "@/lib/types";
import { ExercisePageClient } from "./exercise-page-client";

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