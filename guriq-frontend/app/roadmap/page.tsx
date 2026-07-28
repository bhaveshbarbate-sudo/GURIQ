"use client";

import React from "react";
import { useAuth } from "@/app/AuthContext";
import OnboardingForm from "@/app/components/OnboardingForm";
import { useRouter } from "next/navigation";

export default function RoadmapPage() {
  const { user, isLoading } = useAuth();
  const router = useRouter();

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="text-center">
          <div className="inline-block w-8 h-8 border-4 border-indigo-600 border-t-transparent rounded-full animate-spin mb-4"></div>
          <p className="text-gray-600">Loading...</p>
        </div>
      </div>
    );
  }

  // Redirect to login if not authenticated
  if (!user) {
    router.push("/");
    return null;
  }

  // Show onboarding form
  return <OnboardingForm />;
}