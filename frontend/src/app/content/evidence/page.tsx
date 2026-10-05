"use client";

import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ErrorState } from "@/components/ui/error-state";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ChevronLeft, CheckCircle, AlertCircle, Clock, Award, ArrowRight } from "lucide-react";
import Link from "next/link";
import { getEvidence } from "@/lib/api";
import { EvidenceResponse } from "@/lib/types";
import { useEffect, useState } from "react";

export default function EvidencePage() {
  const [evidence, setEvidence] = useState<EvidenceResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const data = await getEvidence();
      setEvidence(data ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load evidence.");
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
        <LoadingSpinner size="lg" label="Loading your evidence…" />
      </div>
    );
  }

  if (error) {
    return <ErrorState title="Evidence unavailable" message={error} onRetry={load} />;
  }

  // Sort by most recent first
  const sortedEvidence = [...evidence].sort(
    (a, b) => new Date(b.submitted_at).getTime() - new Date(a.submitted_at).getTime()
  );

  return (
    <div className="space-y-8">
      {/* Header */}
      <header>
        <h1 className="text-3xl font-bold tracking-tight text-[#101713]">Evidence</h1>
        <p className="mt-2 text-slate-600">
          Your completed exercises and scores. Evidence is private to you.
        </p>
      </header>

      {/* Summary stats */}
      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardContent className="py-6">
            <div className="flex items-center gap-4">
              <div className="flex-shrink-0 flex items-center justify-center h-12 w-12 rounded-xl bg-emerald-100 text-emerald-700">
                <Award className="h-6 w-6" />
              </div>
              <div>
                <p className="text-3xl font-bold text-[#101713]">{evidence.length}</p>
                <p className="text-sm text-slate-500">Total Submissions</p>
              </div>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-6">
            <div className="flex items-center gap-4">
              <div className="flex-shrink-0 flex items-center justify-center h-12 w-12 rounded-xl bg-blue-100 text-blue-700">
                <CheckCircle className="h-6 w-6" />
              </div>
              <div>
                <p className="text-3xl font-bold text-[#101713]">
                  {evidence.filter(e => (e.score ?? 0) >= 0.7).length}
                </p>
                <p className="text-sm text-slate-500">Passed (≥70%)</p>
              </div>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-6">
            <div className="flex items-center gap-4">
              <div className="flex-shrink-0 flex items-center justify-center h-12 w-12 rounded-xl bg-purple-100 text-purple-700">
                <Clock className="h-6 w-6" />
              </div>
              <div>
                <p className="text-3xl font-bold text-[#101713]">
                  {evidence.length > 0
                    ? new Date(sortedEvidence[0].submitted_at).toLocaleDateString()
                    : "—"}
                </p>
                <p className="text-sm text-slate-500">Most Recent</p>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Evidence list */}
      <section>
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-2xl font-semibold text-[#101713]">Submission History</h2>
        </div>

        {sortedEvidence.length === 0 ? (
          <Card>
            <CardContent className="py-12 text-center">
              <Award className="mx-auto h-12 w-12 text-slate-300" />
              <h3 className="mt-4 text-lg font-medium text-slate-900">No evidence yet</h3>
              <p className="mt-1 text-slate-500">
                Complete exercises to build your evidence portfolio.
              </p>
              <Link href="/content/skills" className="mt-4 inline-block">
                <Button leftIcon={<ArrowRight className="h-4 w-4" />}>Browse Skills</Button>
              </Link>
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-4">
            {sortedEvidence.map((item) => (
              <Card key={item.id} className="group">
                <CardContent className="p-5">
                  <div className="flex items-start justify-between gap-4">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-3">
                        <h3 className="font-medium text-slate-900">{item.exercise_name}</h3>
                        <Badge
                          variant={
                            (item.score ?? 0) >= 0.7 ? "success" :
                            (item.score ?? 0) >= 0.4 ? "warning" : "danger"
                          }
                        >
                          {(item.score ?? 0) >= 0.7 ? "Passed" :
                          (item.score ?? 0) >= 0.4 ? "Partial" : "Needs Work"}
                        </Badge>
                      </div>
                      <div className="mt-1 flex items-center gap-3 text-sm text-slate-500">
                        {item.skill_name && (
                          <span className="flex items-center gap-1">
                            <Award className="h-3.5 w-3.5" />
                            {item.skill_name}
                          </span>
                        )}
                        {item.lesson_name && (
                          <span className="flex items-center gap-1">
                            <Clock className="h-3.5 w-3.5" />
                            {item.lesson_name}
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="flex-shrink-0 flex flex-col items-end gap-2 text-right">
                      <div className="text-sm font-medium text-slate-900">
                        {item.score !== null && item.score !== undefined
                          ? `${Math.round(item.score * 100)}%`
                          : "—"}
                      </div>
                      <div className="text-xs text-slate-500">
                        {new Date(item.submitted_at).toLocaleDateString()}
                      </div>
                    </div>
                  </div>

                  {item.feedback && (
                    <div className="mt-4 pt-4 border-t border-slate-100">
                      <p className="text-sm text-slate-700">{item.feedback}</p>
                    </div>
                  )}
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}