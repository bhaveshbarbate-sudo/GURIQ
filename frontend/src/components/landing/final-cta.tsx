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
    <section className="relative overflow-hidden">
      <div
        className="relative min-h-[420px] w-full"
        style={{
          backgroundImage: "url(/assets/landing/cta.png)",
          backgroundSize: "cover",
          backgroundPosition: "center",
        }}
      >
        <div
          className="absolute inset-0"
          style={{
            background:
              "linear-gradient(180deg, rgba(20,33,26,0.55) 0%, rgba(20,33,26,0.35) 45%, rgba(20,33,26,0.85) 100%)",
          }}
          aria-hidden="true"
        />
        <Reveal className="relative flex min-h-[420px] flex-col items-center justify-center px-4 py-20 text-center">
          <h2 className="max-w-2xl text-balance font-display text-4xl font-bold tracking-tight text-white sm:text-5xl">
            Your journey starts here.
          </h2>
          <p className="mx-auto mt-4 max-w-xl text-balance text-base leading-relaxed text-white/80 sm:text-lg">
            Build skills. Chase your goals. Become the best version of yourself.
          </p>
          <Link
            href={authenticated ? "/dashboard" : "/signup"}
            className="mt-8 inline-flex"
          >
            <Button
              size="lg"
              className="bg-emerald text-white shadow-lg shadow-emerald/30 hover:bg-emerald-hover"
              rightIcon={<ArrowRight size={17} />}
            >
              {authenticated ? "Open Dashboard" : "Get Started Free"}
            </Button>
          </Link>
        </Reveal>
      </div>
    </section>
  );
}