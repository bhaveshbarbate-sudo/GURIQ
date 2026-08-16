import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Inter, Space_Grotesk } from "next/font/google";
import "./globals.css";
import { AuthProvider } from "@/lib/auth";
import { AppShell } from "@/components/layout/app-shell";
import { FloatingNova } from "@/components/floating-nova";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const spaceGrotesk = Space_Grotesk({
  subsets: ["latin"],
  variable: "--font-space-grotesk",
  display: "swap",
});

export const metadata: Metadata = {
  title: {
    default: "GURIQ — Your goals are complicated. Your path doesn’t have to be.",
    template: "%s · GURIQ",
  },
  description:
    "GURIQ is an AI-powered personal growth platform for students and young people. Nova, your AI growth mentor, turns your goals into roadmaps, daily missions, and honest feedback.",
  keywords: ["GURIQ", "Nova", "AI mentor", "career growth", "student success", "roadmap", "missions"],
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${spaceGrotesk.variable}`}>
      <body className="bg-sand-50 text-slate-900 antialiased">
        <AuthProvider>
          <AppShell>{children}</AppShell>
          <FloatingNova />
        </AuthProvider>
      </body>
    </html>
  );
}
