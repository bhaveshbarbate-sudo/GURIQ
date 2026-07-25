import OnboardingForm from "@/components/OnboardingForm";

export default function Home() {
  return (
    <div className="min-h-screen bg-slate-50 px-4 py-10 text-slate-900">
      <main className="mx-auto flex w-full max-w-6xl flex-col gap-10">
        <section className="rounded-[2rem] bg-gradient-to-br from-slate-950 via-slate-900 to-slate-800 px-8 py-12 text-white shadow-2xl shadow-slate-900/20 sm:px-12 sm:py-16">
          <p className="text-sm uppercase tracking-[0.35em] text-slate-400">GURIQ</p>
          <h1 className="mt-5 max-w-3xl text-4xl font-semibold leading-tight sm:text-5xl">
            AI-powered life navigation for your next three months.
          </h1>
          <p className="mt-6 max-w-2xl text-lg leading-8 text-slate-300">
            Answer five onboarding questions and receive a personalized roadmap built around your goals, challenges, and priorities.
          </p>
        </section>

        <OnboardingForm />
      </main>
    </div>
  );
}
