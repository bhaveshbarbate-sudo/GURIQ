import { notFound } from "next/navigation";
import { getLesson, getLessonVersion, listExercises } from "@/lib/api";
import { LessonIdentityResponse, LessonVersionResponse, ExerciseIdentityResponse, ExerciseListResponse } from "@/lib/types";
import { LessonPageClient } from "./lesson-page-client";

interface LessonPageProps {
  params: Promise<{ id: string }>;
}

export default async function LessonPage({ params }: LessonPageProps) {
  const resolvedParams = await params;
  const lessonId = Number(resolvedParams.id);

  let lesson: LessonIdentityResponse | null = null;
  let lessonVersion: LessonVersionResponse | null = null;
  let exercises: ExerciseIdentityResponse[] = [];

  try {
    const [lessonData, versionData, exercisesData] = await Promise.all([
      getLesson(lessonId),
      getLessonVersion(lessonId),
      listExercises(lessonId),
    ]);
    lesson = lessonData;
    lessonVersion = versionData;
    exercises = exercisesData.exercises ?? [];
  } catch {
    notFound();
  }

  if (!lesson) notFound();

  return (
    <LessonPageClient
      initialLesson={lesson}
      initialVersion={lessonVersion}
      initialExercises={exercises}
    />
  );
}