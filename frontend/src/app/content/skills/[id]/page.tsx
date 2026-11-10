import { notFound } from "next/navigation";
import { getSkill, getSkillVersion, listLessons } from "@/lib/api";
import { SkillIdentityResponse, SkillVersionResponse, LessonIdentityResponse, LessonListResponse } from "@/lib/types";
import { SkillPageClient } from "./skill-page-client";

interface SkillPageProps {
  params: Promise<{ id: string }>;
}

export default async function SkillPage({ params }: SkillPageProps) {
  const resolvedParams = await params;
  const skillId = Number(resolvedParams.id);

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