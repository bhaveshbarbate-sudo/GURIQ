"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

export default function RoadmapPage() {
  const [roadmap, setRoadmap] = useState<string | null>(null);
  const [name, setName] = useState<string | null>(null);
  const router = useRouter();

  useEffect(() => {
    const storedRoadmap = sessionStorage.getItem("guriqRoadmap");
    const storedName = sessionStorage.getItem("guriqName");

    if (!storedRoadmap) {
      router.replace("/");
      return;
    }

    setRoadmap(storedRoadmap);
    setName(storedName);
  }, [router]);

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-10 text-slate-900">
      <main className="mx-auto w-full max-w-5xl space-y-8 rounded-[2rem] bg-white px-8 py-12 shadow-2xl shadow-slate-200/80 sm:px-12 sm:py-16">
        <div className="space-y-3">
          <p className="text-sm uppercase tracking-[0.35em] text-slate-500">GURIQ roadmap</p>
          <h1 className="text-4xl font-semibold text-slate-950 sm:text-5xl">
            {name ? `Here’s your 3-month plan, ${name}.` : "Here’s your 3-month plan."}
          </h1>
          <p className="max-w-3xl text-base leading-7 text-slate-600">
            This personalized roadmap was generated from your onboarding answers. Keep it as your guide for the next quarter.
          </p>
        </div>

        {roadmap ? (
          <article className="space-y-6 rounded-3xl border border-slate-200 bg-slate-50 p-8 text-slate-900">
            {roadmap.split("\n\n").map((block, index) => (
              <p key={index} className="text-base leading-8">
                {block}
              </p>
            ))}
          </article>
        ) : (
          <div className="rounded-3xl border border-rose-200 bg-rose-50 p-8 text-rose-900">
            <p className="text-base leading-7">No roadmap data found. Returning to onboarding...</p>
          </div>
        )}
      </main>
    </div>
  );
}
