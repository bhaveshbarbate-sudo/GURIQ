"use client";

import { useEffect, useState } from "react";

type RoadmapItem = {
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
  const [roadmaps, setRoadmaps] = useState<RoadmapItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function loadRoadmaps() {
      try {
        const response = await fetch("/api/roadmaps");
        if (!response.ok) throw new Error("Failed to load roadmaps");
        const data = await response.json();
        setRoadmaps(data || []);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Unknown error");
      } finally {
        setIsLoading(false);
      }
    }
    loadRoadmaps();
  }, []);

  if (isLoading) return <div className="p-8 text-center">Loading...</div>;
  if (error) return <div className="p-8 text-red-600">Error: {error}</div>;
  if (roadmaps.length === 0) return <div className="p-8 text-center">No roadmaps yet. <a href="/" className="text-blue-600">Create one</a></div>;

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-10">
      <main className="mx-auto w-full max-w-4xl">
        <h1 className="text-4xl font-bold mb-8">Your Roadmaps</h1>
        <div className="space-y-6">
          {roadmaps.map((item) => (
            <div key={item.id} className="bg-white rounded-lg shadow p-6">
              <div className="mb-4">
                <h2 className="text-2xl font-semibold">{item.name}</h2>
                <p className="text-gray-500 text-sm">{new Date(item.created_at).toLocaleDateString()}</p>
              </div>
              <div className="mb-4 space-y-2">
                <p><strong>Goal:</strong> {item.focus_area}</p>
                <p><strong>Timeline:</strong> {item.timeline}</p>
                <p><strong>Challenge:</strong> {item.challenge}</p>
              </div>
              <div className="bg-gray-50 p-4 rounded whitespace-pre-wrap text-sm">
                {item.roadmap}
              </div>
            </div>
          ))}
        </div>
      </main>
    </div>
  );
}