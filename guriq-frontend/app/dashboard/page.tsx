"use client";

import { useEffect, useState } from "react";
import { supabase } from "@/lib/supabaseClient";

type HistoryItem = {
  id: number;
  name: string;
  focus_area: string;
  timeline: string;
  challenge: string;
  priority: string;
  roadmap: string;
  created_at: string;
};

export default function DashboardPage() {
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    async function loadHistory() {
      const { data, error } = await supabase
        .from("onboarding_responses")
        .select("id, name, focus_area, timeline, challenge, priority, roadmap, created_at")
        .order("created_at", { ascending: false })
        .limit(20);

      if (error) {
        console.error(error);
        return;
      }

      setHistory(data || []);
      setIsLoading(false);
    }

    loadHistory();
  }, []);

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-10 text-slate-900">
      <main className="mx-auto w-full max-w-6xl space-y-8 rounded-[2rem] bg-white px-8 py-12 shadow-2xl shadow-slate-200/80 sm:px-12 sm:py-16">
        <div className="space-y-3">
          <p className="text-sm uppercase tracking-[0.35em] text-slate-500">Dashboard</p>
          <h1 className="text-4xl font-semibold text-slate-950 sm:text-5xl">Your roadmap history</h1>
          <p className="max-w-3xl text-base leading-7 text-slate-600">
            Review your recently generated onboarding answers and roadmap summaries from Supabase.
          </p>
        </div>

        {isLoading ? (
          <div className="rounded-3xl border border-slate-200 bg-slate-50 p-8 text-slate-700">
            Loading history...
          </div>
        ) : history.length === 0 ? (
          <div className="rounded-3xl border border-slate-200 bg-slate-50 p-8 text-slate-700">
            No roadmap history found.
          </div>
        ) : (
          <div className="space-y-6">
            {history.map((item) => (
              <article key={item.id} className="rounded-3xl border border-slate-200 bg-slate-50 p-6 shadow-sm">
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <p className="text-sm font-semibold text-slate-900">{item.name}</p>
                    <p className="text-sm text-slate-500">{new Date(item.created_at).toLocaleString()}</p>
                  </div>
                  <p className="text-sm text-slate-600">{item.focus_area} · {item.timeline}</p>
                </div>
                <div className="mt-4 flex flex-wrap gap-2 text-sm text-slate-700">
                  <span className="rounded-full bg-slate-100 px-3 py-1">Priority: {item.priority}</span>
                  <span className="rounded-full bg-slate-100 px-3 py-1">Challenge: {item.challenge}</span>
                </div>
                <div className="mt-5 space-y-3 text-sm leading-7 text-slate-800">
                  {item.roadmap.split("\n\n").map((block, index) => (
                    <p key={index}>{block}</p>
                  ))}
                </div>
              </article>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
