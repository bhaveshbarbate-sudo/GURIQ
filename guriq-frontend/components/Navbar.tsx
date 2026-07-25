"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { supabase } from "@/lib/supabaseClient";

export function Navbar() {
  const [session, setSession] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    async function getSession() {
      const { data } = await supabase.auth.getSession();
      setSession(data.session);
    }

    getSession();

    const { data: listener } = supabase.auth.onAuthStateChange((_event, session) => {
      setSession(session);
    });

    return () => {
      listener?.subscription.unsubscribe();
    };
  }, []);

  async function handleSignIn() {
    setLoading(true);
    await supabase.auth.signInWithOAuth({ provider: "google" });
    setLoading(false);
  }

  async function handleSignOut() {
    setLoading(true);
    await supabase.auth.signOut();
    setSession(null);
    setLoading(false);
  }

  return (
    <header className="mb-8 flex flex-col gap-4 rounded-[2rem] bg-white/90 px-6 py-5 shadow-xl shadow-slate-200/60 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <Link href="/" className="text-lg font-semibold text-slate-950">
          GURIQ
        </Link>
        <p className="text-sm text-slate-500">AI-powered life navigation</p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Link
          href="/dashboard"
          className="rounded-2xl border border-slate-300 bg-slate-50 px-4 py-2 text-sm font-semibold text-slate-900 transition hover:bg-slate-100"
        >
          Dashboard
        </Link>
        {session ? (
          <button
            onClick={handleSignOut}
            disabled={loading}
            className="rounded-2xl bg-slate-950 px-4 py-2 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-50"
          >
            Sign out
          </button>
        ) : (
          <button
            onClick={handleSignIn}
            disabled={loading}
            className="rounded-2xl bg-slate-950 px-4 py-2 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-50"
          >
            {loading ? "Signing in..." : "Sign in"}
          </button>
        )}
      </div>
    </header>
  );
}
