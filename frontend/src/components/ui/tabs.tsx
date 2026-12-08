"use client";

import { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface TabItem {
  id: string;
  label: string;
  icon?: ReactNode;
  count?: number;
}

export interface TabsProps {
  tabs: TabItem[];
  activeTab: string;
  onChange: (tabId: string) => void;
  variant?: "default" | "underline";
  className?: string;
}

export function Tabs({ tabs, activeTab, onChange, variant = "default", className }: TabsProps) {
  return (
    <div
      className={cn(className)}
      role="tablist"
      aria-label="Tabs"
    >
      {variant === "underline" ? (
        <div className="flex gap-1 overflow-x-auto pb-1 -mb-1">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              role="tab"
              aria-selected={activeTab === tab.id}
              aria-controls={`${tab.id}-panel`}
              id={`${tab.id}-trigger`}
              onClick={() => onChange(tab.id)}
              className={cn(
                "flex-shrink-0 px-4 py-2 text-sm font-medium transition-colors",
                "rounded-md",
                activeTab === tab.id
                  ? "text-white border-b-2 border-emerald-600 -mb-px bg-emerald-600"
                  : "text-slate-500 hover:text-emerald-700 hover:bg-slate-50"
              )}
            >
              <span className="flex items-center gap-1.5">
                {tab.icon && <span className="h-4 w-4" aria-hidden="true">{tab.icon}</span>}
                {tab.label}
                {tab.count !== undefined && (
                  <span className={cn(
                    "text-xs font-medium px-1.5 py-0.5 rounded-full",
                    activeTab === tab.id
                      ? "bg-emerald-100 text-emerald-800"
                      : "bg-slate-100 text-slate-500"
                  )}>
                    {tab.count}
                  </span>
                )}
              </span>
            </button>
          ))}
        </div>
      ) : (
        <div className="flex gap-1 bg-muted p-1 rounded-lg">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              role="tab"
              aria-selected={activeTab === tab.id}
              aria-controls={`${tab.id}-panel`}
              id={`${tab.id}-trigger`}
              onClick={() => onChange(tab.id)}
              className={cn(
                "flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-md transition-all",
                activeTab === tab.id
                  ? "bg-surface text-primary shadow-sm"
                  : "text-secondary hover:text-primary"
              )}
            >
              {tab.icon && <span className="h-4 w-4" aria-hidden="true">{tab.icon}</span>}
              {tab.label}
              {tab.count !== undefined && (
                <span className={cn(
                  "text-xs font-medium px-1.5 py-0.5 rounded-full",
                  activeTab === tab.id
                    ? "bg-primary/20 text-primary"
                    : "bg-transparent text-secondary"
                )}>
                  {tab.count}
                </span>
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export interface TabPanelProps extends HTMLAttributes<HTMLDivElement> {
  tabId: string;
  activeTab: string;
  children: ReactNode;
}

export function TabPanel({ tabId, activeTab, children, className, ...props }: TabPanelProps) {
  if (activeTab !== tabId) return null;

  return (
    <div
      role="tabpanel"
      id={`${tabId}-panel`}
      aria-labelledby={`${tabId}-trigger`}
      className={cn("mt-4", className)}
      {...props}
    >
      {children}
    </div>
  );
}