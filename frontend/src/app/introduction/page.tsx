"use client";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { submitIntroduction } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Sparkles } from "lucide-react";

const FOCUS_AREAS = ["Studies", "Career/Skills", "Building something", "Financial growth", "Personal growth", "Mix"];
const CHALLENGES = ["I don't know where to start", "Consistency", "Lack of time", "Not knowing what to learn", "Motivation", "Something else"];
const TIME_RANGES = ["Under 30 minutes", "30-60 minutes", "1-2 hours", "2-4 hours", "4+ hours"];

type QuestionKey = "name" | "focus_area" | "goal" | "challenge" | "daily_time";

interface IntroAnswers { name: string; focus_area: string; goal: string; challenge: string; daily_time: string; }

const QUESTIONS: { key: QuestionKey; label: string; description: string }[] = [
  { key: "name", label: "What should Nova call you?", description: "Your name — keep it simple." },
  { key: "focus_area", label: "What are you mainly focused on right now?", description: "Pick the area you care about most." },
  { key: "goal", label: "What are you trying to achieve right now?", description: "A short sentence about your goal." },
  { key: "challenge", label: "What is your biggest current challenge?", description: "What stands in your way right now?" },
  { key: "daily_time", label: "How much realistic time can you invest each day?", description: "Be honest — consistency beats intensity." },
];

export default function IntroductionPage() {
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [answers, setAnswers] = useState<IntroAnswers>({ name: "", focus_area: "", goal: "", challenge: "", daily_time: "" });
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  function handleTextAnswer(key: QuestionKey, value: string) { setAnswers(p => ({ ...p, [key]: value })); setError(null); }
  function handleOptionSelect(key: QuestionKey, value: string) { setAnswers(p => ({ ...p, [key]: value })); setError(null); }

  function canProceed() {
    const q = QUESTIONS[step]; if (!q) return false;
    const val = answers[q.key];
    return q.key === "name" ? val.trim().length > 0 : val.length > 0;
  }

  function handleNext() {
    if (!canProceed()) { setError("Please fill in this field to continue."); return; }
    if (step < QUESTIONS.length - 1) setStep(s => s + 1);
    else handleSubmit();
  }

  async function handleSubmit() {
    setSubmitting(true); setError(null);
    try {
      console.log("[IntroductionPage] Submitting introduction answers:", answers);
      await submitIntroduction(answers);
      console.log("[IntroductionPage] submitIntroduction succeeded, pushing to /dashboard");
      router.push("/dashboard");
    } catch (err: any) {
      console.error("[IntroductionPage] submitIntroduction failed:", err);
      setError(err.message || "Could not save your introduction.");
    } finally { setSubmitting(false); }
  }

  function handleBack() { if (step > 0) { setStep(s => s - 1); setError(null); } }

  const currentQ = QUESTIONS[step];
  const progress = ((step + 1) / QUESTIONS.length) * 100;

  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-gradient-to-br from-slate-50 to-emerald-50/30 px-4 py-12">
      <div className="w-full max-w-md">
        <div className="mb-8 flex items-center justify-center gap-2">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500 to-cyan-500 text-white shadow-sm">
            <Sparkles size={20} />
          </div>
          <span className="text-xl font-bold tracking-tight text-slate-900">GURIQ</span>
        </div>
        <div className="mb-6">
          <div className="mb-2 flex items-center justify-between text-xs text-slate-500">
            <span>Step {step + 1} of {QUESTIONS.length}</span>
            <span>{Math.round(progress)}%</span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
            <div className="h-full rounded-full bg-emerald-500 transition-all duration-500 ease-out" style={{ width: `${progress}%` }} />
          </div>
        </div>
        <Card className="border-white/70 bg-white/90 shadow-xl shadow-slate-200/50">
          <CardHeader>
            <CardTitle className="text-lg font-semibold text-slate-900">{currentQ?.label}</CardTitle>
            <p className="text-sm text-slate-500">{currentQ?.description}</p>
          </CardHeader>
          <CardContent className="space-y-4">
            {currentQ?.key === "name" && (
              <input type="text" placeholder="e.g. Alex" value={answers.name} onChange={e => handleTextAnswer("name", e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 placeholder-slate-400 focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20" autoFocus maxLength={100} />
            )}
            {currentQ?.key === "goal" && (
              <textarea placeholder="e.g. Learn Python to build web apps" value={answers.goal} onChange={e => handleTextAnswer("goal", e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 placeholder-slate-400 focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/20" autoFocus maxLength={500} rows={3} />
            )}
            {currentQ?.key === "focus_area" && (
              <div className="grid grid-cols-2 gap-2">
                {FOCUS_AREAS.map(area => (
                  <button key={area} onClick={() => handleOptionSelect("focus_area", area)}
                    className={`rounded-xl border-2 px-4 py-3 text-sm font-medium transition-all duration-200 ${answers.focus_area === area ? "border-emerald-500 bg-emerald-50 text-emerald-700" : "border-slate-200 bg-white text-slate-700 hover:border-emerald-300 hover:bg-emerald-50/50"}`}>
                    {area}
                  </button>
                ))}
              </div>
            )}
            {currentQ?.key === "challenge" && (
              <div className="grid grid-cols-1 gap-2">
                {CHALLENGES.map(ch => (
                  <button key={ch} onClick={() => handleOptionSelect("challenge", ch)}
                    className={`rounded-xl border-2 px-4 py-3 text-left text-sm font-medium transition-all duration-200 ${answers.challenge === ch ? "border-emerald-500 bg-emerald-50 text-emerald-700" : "border-slate-200 bg-white text-slate-700 hover:border-emerald-300 hover:bg-emerald-50/50"}`}>
                    {ch}
                  </button>
                ))}
              </div>
            )}
            {currentQ?.key === "daily_time" && (
              <div className="grid grid-cols-1 gap-2">
                {TIME_RANGES.map(t => (
                  <button key={t} onClick={() => handleOptionSelect("daily_time", t)}
                    className={`rounded-xl border-2 px-4 py-3 text-left text-sm font-medium transition-all duration-200 ${answers.daily_time === t ? "border-emerald-500 bg-emerald-50 text-emerald-700" : "border-slate-200 bg-white text-slate-700 hover:border-emerald-300 hover:bg-emerald-50/50"}`}>
                    {t}
                  </button>
                ))}
              </div>
            )}
            {error && <p className="text-sm text-rose-600">{error}</p>}
            <div className="flex items-center justify-between pt-2">
              {step > 0 ? <Button variant="outline" onClick={handleBack}>Back</Button> : <div />}
              <Button onClick={handleNext} disabled={!canProceed()} isLoading={submitting} className="bg-emerald-600 hover:bg-emerald-700">
                {step === QUESTIONS.length - 1 ? "Start My Journey" : "Next"}
              </Button>
            </div>
          </CardContent>
        </Card>
        <p className="mt-6 text-center text-xs text-slate-500">This helps Nova personalize your experience. You can update these later.</p>
      </div>
    </main>
  );
}
