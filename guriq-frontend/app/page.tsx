"use client";

import { useAuth } from "./AuthContext";
import LoginForm from "./components/LoginForm";
import OnboardingForm from "./components/OnboardingForm";

export default function Home() {
  const { user, isLoading } = useAuth();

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

  // Show login form if not authenticated
  if (!user) {
    return <LoginForm />;
  }

  // Show onboarding/roadmap form if authenticated
  return <OnboardingForm />;
}