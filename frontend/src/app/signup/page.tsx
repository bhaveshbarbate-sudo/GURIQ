"use client";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/lib/auth";
import { routeAfterAuth } from "@/lib/flow";
import { Sparkles } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

export default function SignupPage() {
  const { signup, status } = useAuth();
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    if (status === "authenticated") {
      console.log("[SignupPage] useEffect: status=authenticated, calling routeAfterAuth");
      routeAfterAuth().then((dest) => {
        console.log("[SignupPage] routeAfterAuth resolved to:", dest);
        router.push(dest);
      }).catch((err) => {
        console.error("[SignupPage] routeAfterAuth failed:", err);
      });
    }
  }, [status, router]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    console.log("[SignupPage] Form submitted");
    console.log("[SignupPage] Clearing error");
    setError(null);
    console.log("[SignupPage] Setting loading");
    setIsLoading(true);
    try {
      console.log("[SignupPage] Calling signup API...");
      await signup(email, password, fullName);
      console.log("[SignupPage] Signup API succeeded");
      const dest = await routeAfterAuth();
      console.log("[SignupPage] routeAfterAuth returned:", dest);
      router.push(dest);
    } catch (err) {
      console.error("[SignupPage] Signup failed:", err);
      setError(err instanceof Error ? err.message : "Could not create account.");
    } finally {
      console.log("[SignupPage] Clearing loading");
      setIsLoading(false);
    }
  }

  return (
    <main className="grid min-h-screen place-items-center bg-gradient-to-br from-slate-50 to-emerald-50/30 px-4 py-12">
      <div className="w-full max-w-md">
        <div className="mb-8 flex items-center justify-center gap-2">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500 to-cyan-500 text-white shadow-sm">
            <Sparkles size={20} />
          </div>
          <span className="text-xl font-bold tracking-tight text-slate-900">GURIQ</span>
        </div>

        <Card className="border-white/70 bg-white/90 shadow-xl shadow-slate-200/50">
          <CardHeader>
            <CardTitle>Start your journey</CardTitle>
            <CardDescription>Create an account and let Nova guide your growth.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4">
              <Input
                id="fullName"
                label="Full name"
                type="text"
                placeholder="Alex Rivera"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
              <Input
                id="email"
                label="Email"
                type="email"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
              <Input
                id="password"
                label="Password"
                type="password"
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
              {error && <p className="text-sm text-rose-600">{error}</p>}
              <Button type="submit" className="w-full" isLoading={isLoading}>
                Create account
              </Button>
            </form>
          </CardContent>
        </Card>

        <p className="mt-6 text-center text-sm text-slate-600">
          Already have an account?{" "}
          <Link href="/login" className="font-medium text-emerald-700 hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </main>
  );
}