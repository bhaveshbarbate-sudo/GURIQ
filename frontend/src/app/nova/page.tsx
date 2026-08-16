"use client";

import { NovaChat } from "@/components/nova-chat";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ProtectedRoute } from "@/components/protected-route";
import { getAIHealth } from "@/lib/api";
import { AIHealthResponse } from "@/lib/types";
import { Bot, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";

export default function NovaPage() {
  return (
    <ProtectedRoute>
      <Nova />
    </ProtectedRoute>
  );
}

function Nova() {
  const [health, setHealth] = useState<AIHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    try {
      const data = await getAIHealth();
      setHealth(data);
    } catch {
      setHealth({ status: "unavailable", healthy: false, detail: "Nova is not responding." });
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">Nova</h1>
        <p className="text-sm text-slate-500">Your wise, disciplined, and supportive AI mentor.</p>
      </header>

      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500 to-cyan-500 text-white shadow-sm">
                <Bot size={20} />
              </div>
              <div>
                <CardTitle>Nova status</CardTitle>
                <CardDescription>Real-time AI service health.</CardDescription>
              </div>
            </div>
            <button
              onClick={load}
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
              aria-label="Refresh status"
            >
              <RefreshCw size={16} />
            </button>
          </div>
        </CardHeader>
        <CardContent>
          {loading ? (
            <LoadingSpinner label="Checking Nova…" />
          ) : health?.healthy ? (
            <div className="inline-flex items-center gap-2 rounded-full bg-emerald-100 px-3 py-1 text-sm font-medium text-emerald-800">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
              {health.status || "Online"}
            </div>
          ) : (
            <EmptyState
              icon={Bot}
              title="Nova is offline"
              description={health?.detail || "The AI service is not responding. Try again later."}
              actionLabel="Retry"
              onAction={load}
            />
          )}
        </CardContent>
      </Card>

      <NovaChat className="h-[min(70vh,640px)]" />
    </div>
  );
}
