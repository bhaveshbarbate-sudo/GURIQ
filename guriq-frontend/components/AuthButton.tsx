"use client";

import { supabase } from "@/lib/supabaseClient";
import { useState } from "react";

export function AuthButton() {
  const [isLoading, setIsLoading] = useState(false);

  async function handleLogin() {
    setIsLoading(true);
    await supabase.auth.signInWithOAuth({ provider: "google" });
    setIsLoading(false);
  }

  async function handleLogout() {
    setIsLoading(true);
    await supabase.auth.signOut();
    setIsLoading(false);
    window.location.reload();
  }

  return (
    <div className="flex gap-3">
      <button
        type="button"
        onClick={handleLogin}
        disabled={isLoading}
        className="rounded-2xl bg-slate-950 px-5 py-3 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-50"
      >
        {isLoading ? "Please wait..." : "Sign in with Google"}
      </button>
      <button
        type="button"
        onClick={handleLogout}
        disabled={isLoading}
        className="rounded-2xl border border-slate-300 bg-white px-5 py-3 text-sm font-semibold text-slate-900 transition hover:border-slate-400 disabled:opacity-50"
      >
        Sign out
      </button>
    </div>
  );
}
