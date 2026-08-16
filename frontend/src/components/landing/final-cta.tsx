"use client";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/auth";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { Reveal } from "./reveal";

export function FinalCta() {
  const { status } = useAuth();
  const authenticated = status === "authenticated";

  return (
    <section className="px-4 pb-24 pt-8 sm:px-6">
      <Reveal className="mx-auto max-w-4xl">
        <div className="relative overflow-hidden rounded-[2rem] bg-gradient-to-br from-emerald-600 via-teal-600 to-cyan-600 px-6 py-16 text-center shadow-[0_32px_80px_rgba(5,150,105,0.25)] sm:px-12">
          <div
            aria-hidden
            className="pointer-events-none absolute inset-0 bg-[radial-gradient(30rem_16rem_at_50%_-20%,rgba(255,255,255,0.22),transparent)]"
          />
          <div className="relative">
            <h2 className="text-balance font-display text-3xl font-bold tracking-tight text-white sm:text-4xl">
              Ready to find your way?
            </h2>
            <p className="mx-auto mt-4 max-w-xl text-balance text-base leading-relaxed text-emerald-50">
              Start with a short conversation. Nova will help you turn what you want into a path
              you can actually walk — one mission at a time.
            </p>
            <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
              <Link href={authenticated ? "/dashboard" : "/signup"}>
                <Button
                  size="lg"
                  className="bg-white text-emerald-700 shadow-lg hover:bg-emerald-50 focus:ring-white/40"
                  rightIcon={<ArrowRight size={17} />}
                >
                  {authenticated ? "Open Dashboard" : "Start Your Journey"}
                </Button>
              </Link>
            </div>
            {!authenticated && (
              <p className="mt-5 text-sm text-emerald-100/90">
                Already have an account?{" "}
                <Link href="/login" className="font-semibold text-white underline-offset-2 hover:underline">
                  Log in
                </Link>
              </p>
            )}
          </div>
        </div>
      </Reveal>
    </section>
  );
}
