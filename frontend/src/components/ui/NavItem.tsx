import { cn } from "@/lib/utils";
import Link from "next/link";

export interface NavItemProps {
  href: string;
  label: React.ReactNode;
  active?: boolean;
  icon?: React.ReactNode;
  className?: string;
}

export function NavItem({ href, label, active = false, icon, className }: NavItemProps) {
  return (
    <Link
      href={href}
      className={cn("qm-nav-item", active && "qm-nav-item--active", className)}
      aria-current={active ? "page" : undefined}
    >
      {icon}
      <span>{label}</span>
    </Link>
  );
}
