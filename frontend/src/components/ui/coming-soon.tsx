"use client";

import { LucideIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { NovaMascot } from "@/components/nova-mascot";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { cn } from "@/lib/utils";

interface ComingSoonProps {
  icon?: LucideIcon;
  title: string;
  description: string;
  features?: string[];
  actionLabel?: string;
  actionHref?: string;
  variant?: "feature" | "content" | "page";
  className?: string;
}

export function ComingSoon({
  icon: Icon,
  title,
  description,
  features = [],
  actionLabel,
  actionHref,
  variant = "feature",
  className,
}: ComingSoonProps) {
  if (variant === "content") {
    return (
      <div className={cn("rounded-2xl border border-dashed border-slate-300 bg-slate-50/50 p-8 text-center", className)}>
        {Icon && <Icon className="mx-auto mb-4 h-12 w-12 text-slate-400" strokeWidth={1.5} />}
        <h3 className="text-lg font-semibold text-deep-forest">{title}</h3>
        <p className="mt-2 max-w-md mx-auto text-sm text-slate-500">{description}</p>
        {features.length > 0 && (
          <ul className="mt-6 max-w-xs mx-auto space-y-2 text-left text-sm text-slate-600">
            {features.map((feature, i) => (
              <li key={i} className="flex items-center gap-2">
                <span className="h-1.5 w-1.5 rounded-full bg-slate-300 flex-shrink-0 mt-0.5" />
                {feature}
              </li>
            ))}
          </ul>
        )}
        {actionLabel && actionHref && (
          <Link href={actionHref} className="mt-6 inline-block">
            <Button variant="outline" size="sm" leftIcon={<ArrowRight className="h-4 w-4" />}>
              {actionLabel}
            </Button>
          </Link>
        )}
      </div>
    );
  }

  if (variant === "page") {
    return (
      <div className={cn("min-h-[calc(100vh-288px)] bg-mist flex items-center justify-center p-6", className)}>
        <div className="w-full max-w-2xl text-center">
          <NovaMascot size="xl" variant="focused" className="mx-auto mb-6" />
          <h1 className="text-3xl font-bold tracking-tight text-deep-forest">{title}</h1>
          <p className="mt-4 text-slate-600 max-w-xl mx-auto">{description}</p>
          {features.length > 0 && (
            <div className="mt-8 max-w-md mx-auto space-y-3 text-left">
              {features.map((feature, i) => (
                <div key={i} className="flex items-start gap-3 rounded-xl p-4 bg-white border border-slate-200/60">
                  <div className="flex-shrink-0 flex items-center justify-center h-8 w-8 rounded-lg bg-primary/10 text-primary">
                    <span className="text-sm font-medium">{i + 1}</span>
                  </div>
                  <p className="text-sm text-slate-700">{feature}</p>
                </div>
              ))}
            </div>
          )}
          {actionLabel && actionHref && (
            <Link href={actionHref} className="mt-8 inline-block">
              <Button size="lg" leftIcon={<ArrowRight className="h-4 w-4" />}>
                {actionLabel}
              </Button>
            </Link>
          )}
        </div>
      </div>
    );
  }

  // Default "feature" variant - inline card
  return (
    <div className={cn("rounded-2xl border border-dashed border-slate-300 bg-slate-50/50 p-6", className)}>
      <div className="flex items-start gap-4">
        {Icon && (
          <div className="flex-shrink-0 flex items-center justify-center h-12 w-12 rounded-xl bg-primary/10 text-primary">
            <Icon className="h-6 w-6" strokeWidth={2} />
          </div>
        )}
        <div className="flex-1 min-w-0">
          <h3 className="font-semibold text-deep-forest">{title}</h3>
          <p className="mt-1 text-sm text-slate-500">{description}</p>
          {features.length > 0 && (
            <ul className="mt-3 space-y-1 text-sm text-slate-600">
              {features.map((feature, i) => (
                <li key={i} className="flex items-center gap-2">
                  <span className="h-1.5 w-1.5 rounded-full bg-slate-300 flex-shrink-0 mt-0.5" />
                  {feature}
                </li>
              ))}
            </ul>
          )}
          {actionLabel && actionHref && (
            <Link href={actionHref} className="mt-3 inline-block">
              <Button variant="outline" size="sm" leftIcon={<ArrowRight className="h-4 w-4" />}>
                {actionLabel}
              </Button>
            </Link>
          )}
        </div>
      </div>
    </div>
  );
}