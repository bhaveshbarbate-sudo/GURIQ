"use client";

import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ErrorState } from "@/components/ui/error-state";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { ArrowRight, BookOpen, Target } from "lucide-react";
import Link from "next/link";
import { listSkills } from "@/lib/api";
import { SkillIdentityResponse, SkillListResponse } from "@/lib/types";
import { useEffect, useState } from "react";

export default function SkillsPage() {
  const [skills, setSkills] = useState<SkillIdentityResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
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
  }

  useEffect(() => {
    load();
  }, []);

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
      <header>
        <h1 className="text-3xl font-bold tracking-tight text-[#101713]">Skills</h1>
        <p className="mt-2 text-slate-600">
          Browse available skills. Each skill contains lessons and exercises to help you grow.
        </p>
      </header>

      {/* Skills Grid */}
      {skills.length === 0 ? (
        <div className="text-center py-12">
          <BookOpen className="mx-auto h-12 w-12 text-slate-300" />
          <h2 className="mt-4 text-lg font-medium text-slate-900">No skills yet</h2>
          <p className="mt-1 text-slate-500">
            Check back soon — new skills are added regularly.
          </p>
        </div>
      ) : (
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {skills.map((skill) => (
            <Card key={skill.id} className="h-full">
              <CardHeader>
                <div className="flex items-start justify-between gap-4">
                  <div className="flex-1 min-w-0">
                    <CardTitle className="text-lg">{skill.name}</CardTitle>
                    {skill.description && (
                      <p className="mt-2 text-sm text-slate-600 line-clamp-2">
                        {skill.description}
                      </p>
                    )}
                  </div>
                  <div className="flex-shrink-0">
                    <Target className="h-8 w-8 text-emerald-600" />
                  </div>
                </div>
              </CardHeader>
              <CardContent>
                <Link
                  href={`/content/skills/${skill.id}`}
                  className="inline-flex items-center gap-2 text-sm font-medium text-emerald-700 hover:underline"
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