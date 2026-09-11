import { cn } from "@/lib/utils";
import Link from "next/link";
import { designTokens } from "@/lib/design-tokens";

interface GlassStatCardProps {
  label: string;
  value: string;
  icon: React.ElementType;
  href: string;
  trend?: string;
  trendUp?: boolean;
}

export function GlassStatCard({ label, value, icon: Icon, href, trend, trendUp }: GlassStatCardProps) {
  return (
    <Link href={href} className="group block">
      <div className={cn(
        "glass rounded-2xl p-5",
        "transition-all duration-200 group-hover:-translate-y-0.5 group-hover:shadow-glass/80",
      )}>
        <div className="flex items-start justify-between">
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-slate-500">{label}</p>
            <p className="mt-1 text-xl font-semibold text-slate-900 line-clamp-2">{value}</p>
            {trend && (
              <p className={cn("mt-1 text-xs font-medium", trendUp ? "text-emerald-600" : "text-rose-600")}>
                {trend}
              </p>
            )}
          </div>
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-50/80 text-emerald-600 backdrop-blur-sm">
            <Icon size={20} />
          </div>
        </div>
      </div>
    </Link>
  );
}