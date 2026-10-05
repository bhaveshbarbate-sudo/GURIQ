"use client";

import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ErrorState } from "@/components/ui/error-state";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { ArrowRight, BookOpen, ChevronLeft, Play, Clock } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { getSkill, getSkillVersion, listLessons } from "@/lib/api";
import { SkillIdentityResponse, SkillVersionResponse, LessonIdentityResponse, LessonListResponse } from "@/lib/types";
import { useEffect, useState } from "react";

interface SkillPageProps {
  params: Promise<{ id: string }>;
}

export default async function SkillPage({ params }: SkillPageProps) {
  const resolvedParams = await params;
  const skillId = Number(resolvedParams.id);

  // Server-side fetch for initial data
  let skill: SkillIdentityResponse | null = null;
  let skillVersion: SkillVersionResponse | null = null;
  let lessons: LessonIdentityResponse[] = [];

  try {
    const [skillData, versionData, lessonsData] = await Promise.all([
      getSkill(skillId),
      getSkillVersion(skillId),
      listLessons(skillId),
    ]);
    skill = skillData;
    skillVersion = versionData;
    lessons = lessonsData.lessons ?? [];
  } catch {
    notFound();
  }

  if (!skill) notFound();

  return (
    <SkillPageClient
      initialSkill={skill}
      initialVersion={skillVersion}
      initialLessons={lessons}
    />
  );
}

function SkillPageClient({
  initialSkill,
  initialVersion,
  initialLessons,
}: {
  initialSkill: SkillIdentityResponse;
  initialVersion: SkillVersionResponse | null;
  initialLessons: LessonIdentityResponse[];
}) {
  const [lessons, setLessons] = useState<LessonIdentityResponse[]>(initialLessons);
  const [loading, setLoading] = useState(false);

  async function refreshLessons() {
    setLoading(true);
    try {
      const data = await listLessons(initialSkill.id);
      setLessons(data.lessons ?? []);
    } catch (err) {
      console.error("Failed to refresh lessons:", err);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-8">
      {/* Header with back link */}
      <header className="flex items-center gap-4">
        <Link
          href="/content/skills"
          className="p-2 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-100 transition-colors"
          aria-label="Back to skills"
        >
          <ChevronLeft className="h-5 w-5" />
        </Link>
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-[#101713]">
            {initialSkill.name}
          </h1>
          {initialSkill.description && (
            <p className="mt-2 text-slate-600 max-w-2xl">{initialSkill.description}</p>
          )}
        </div>
      </header>

      {/* Skill meta */}
      {initialVersion && (
        <div className="flex items-center gap-6 text-sm text-slate-600">
          <span className="flex items-center gap-1">
            <BookOpen className="h-4 w-4" />
            {lessons.length} lesson{lessons.length !== 1 ? "s" : ""}
          </span>
          <span className="flex items-center gap-1">
            <Clock className="h-4 w-4" />
            v{initialVersion.version}
          </span>
        </div>
      )}

      {/* Lessons list */}
      <section>
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-2xl font-semibold text-[#101713]">Lessons</h2>
        </div>

        {lessons.length === 0 ? (
          <Card>
            <CardContent className="py-12 text-center">
              <BookOpen className="mx-auto h-12 w-12 text-slate-300" />
              <h3 className="mt-4 text-lg font-medium text-slate-900">No lessons yet</h3>
              <p className="mt-1 text-slate-500">
                Lessons for this skill will appear here when available.
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-4">
            {lessons.map((lesson, index) => (
              <Card key={lesson.id} className="group">
                <CardContent className="flex items-center gap-4 p-5">
                  <div className="flex-shrink-0 flex items-center justify-center h-10 w-10 rounded-xl bg-emerald-50 text-emerald-700">
                    <span className="text-lg font-bold">{index + 1}</span>
                  </div>
                  <div className="flex-1 min-w-0">
                    <Link
                      href={`/content/lessons/${lesson.id}`}
                      className="group"
                    >
                      <h3 className="font-medium text-slate-900 group-hover:text-emerald-700 transition-colors">
                        {lesson.name}
                      </h3>
                      {lesson.description && (
                        <p className="mt-1 text-sm text-slate-600 line-clamp-1">
                          {lesson.description}
                        </p>
                      )}
                    </Link>
                  </div>
                  <Link
                    href={`/content/lessons/${lesson.id}`}
                    className="flex-shrink-0 inline-flex items-center gap-1 text-sm font-medium text-emerald-700 hover:underline group-hover:opacity-100 opacity-0 transition-opacity"
                  >
                    Start lesson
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