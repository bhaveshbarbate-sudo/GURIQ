import { cn } from "@/lib/utils";

interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  error?: string;
}

export function Textarea({ label, error, className, ...props }: TextareaProps) {
  return (
    <div className={cn("w-full", className)}>
      {label && (
        <label className="mb-1.5 block text-sm font-medium text-slate-700" htmlFor={props.id}>
          {label}
        </label>
      )}
      <textarea
        className={cn(
          "min-h-[100px] w-full rounded-xl border bg-white/70 px-4 py-3 text-sm text-slate-900",
          "placeholder:text-slate-400",
          "focus:border-emerald-400 focus:outline-none focus:ring-4 focus:ring-emerald-500/15",
          "transition-all duration-200",
          error
            ? "border-rose-300 focus:border-rose-400 focus:ring-rose-500/15"
            : "border-slate-200 hover:border-slate-300"
        )}
        {...props}
      />
      {error && <p className="mt-1.5 text-xs text-rose-600">{error}</p>}
    </div>
  );
}
