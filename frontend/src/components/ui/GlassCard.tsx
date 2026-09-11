import { cn } from "@/lib/utils";

interface GlassCardProps extends React.HTMLAttributes<HTMLDivElement> {
  children: React.ReactNode;
  className?: string;
}

export function GlassCard({ children, className, ...props }: GlassCardProps) {
  return (
    <div
      className={cn(
        "glass rounded-2xl p-6 shadow-glass",
        "transition-all duration-200 hover:shadow-glass/80",
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}