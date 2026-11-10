"use client";

import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ErrorState } from "@/components/ui/error-state";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ComingSoon } from "@/components/ui/coming-soon";
import { NovaMascot } from "@/components/nova-mascot";
import { Button } from "@/components/ui/button";
import { ArrowRight, BookOpen, Target, Sparkles } from "lucide-react";
import Link from "next/link";
import { listSkills } from "@/lib/api";
import { SkillIdentityResponse, SkillListResponse } from "@/lib/types";
import { useEffect, useState, useCallback } from "react";

export default function SkillsPage() {
  const [skills, setSkills] = useState<SkillIdentityResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data: SkillListResponse = await listSkills();
      setSkills(data.skills ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load skills.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // Initial data fetch on mount is the standard React pattern for client components.
    // The load function calls setState, but this is intentional for one-time data loading.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, [load]);

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[calc(100vh-288px)]">
        <LoadingSpinner size="lg" label="Loading skills…" />
      </div>
    );
  }

  if (error) {
    return <ErrorState title="Skills unavailable" message={error} onRetry={load} />;
  }

  return (
    <div className="space-y-8">
      {/* Header */}
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-deep-forest">Skills Library</h1>
          <p className="mt-2 text-slate-600">
            Browse available skills. Each skill contains lessons and exercises to help you grow.
          </p>
        </div>
        <div className="flex-shrink-0">
          <NovaMascot size="md" variant="focused" />
        </div>
      </header>

      {/* Skills Grid */}
      {skills.length === 0 ? (
        <ComingSoon
          variant="content"
          icon={BookOpen}
          title="Skills Library — Coming Soon"
          description="The skills library is being populated with curated content. Skills, lessons, and exercises will appear here once available."
          features={[
            "Curated skill tracks",
            "Lessons with exercises",
            "Progress tracking per skill",
          ]}
          actionLabel="Browse all content"
          actionHref="/content/skills"
        />
      ) : (
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {skills.map((skill) => (
            <Card key={skill.id} className="h-full overflow-hidden">
              <CardHeader className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-2">
                    <Sparkles size={14} className="text-guriq" />
                    <CardTitle className="text-lg">{skill.name}</CardTitle>
                  </div>
                  {skill.description && (
                    <p className="mt-2 text-sm text-slate-600 line-clamp-2">
                      {skill.description}
                    </p>
                  )}
                </div>
                <div className="flex-shrink-0">
                  <Target className="h-8 w-8 text-guriq" />
                </div>
              </CardHeader>
              <CardContent>
                <Link
                  href={`/content/skills/${skill.id}`}
                  className="inline-flex items-center gap-2 text-sm font-medium text-guriq hover:underline"
                >
                  View lessons
                  <ArrowRight size={14} />
                </Link>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}