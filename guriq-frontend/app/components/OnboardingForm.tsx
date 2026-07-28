"use client";

import React, { useState } from 'react';
import { useAuth } from "@/app/AuthContext";
import { useRouter } from "next/navigation";
import RoadmapRenderer from "./RoadmapRenderer";

const API_BASE_URL = "http://localhost:8000";

const OnboardingForm = () => {
  const [name, setName] = useState('');
  const [challenge, setChallenge] = useState('');
  const [timeframe, setTimeframe] = useState('3');
  const [weeklyTime, setWeeklyTime] = useState('5-10');
  const [experienceLevel, setExperienceLevel] = useState('Beginner');
  const [learningStyle, setLearningStyle] = useState('Visual');
  
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [roadmap, setRoadmap] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);
  const [validationErrors, setValidationErrors] = useState<Record<string, string>>({});

  const { token, logout } = useAuth();
  const router = useRouter();

  const validateForm = () => {
    const errors: Record<string, string> = {};

    if (!name.trim()) {
      errors.name = 'Name is required';
    } else if (name.trim().length < 2) {
      errors.name = 'Name must be at least 2 characters';
    }

    if (!challenge.trim()) {
      errors.challenge = 'Challenge or goal is required';
    } else if (challenge.trim().length < 5) {
      errors.challenge = 'Please describe your challenge in at least 5 characters';
    }

    setValidationErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const submitForm = async () => {
    try {
      setRoadmap("");

      const response = await fetch(`${API_BASE_URL}/roadmap-stream`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${token}`
        },
        body: JSON.stringify({
          name: name || "Friend",
          focus_area: challenge,
          timeline: `${timeframe} months`,
          challenge: challenge,
          priority: experienceLevel,
          weekly_time: weeklyTime,
          learning_style: learningStyle,
        }),
      });

      if (!response.ok) {
        throw new Error(`Server error: ${response.status}`);
      }

      const reader = response.body?.getReader();
      const decoder = new TextDecoder();
      let fullRoadmap = "";

      while (reader) {
        const { done, value } = await reader.read();
        if (done) break;

        const chunk = decoder.decode(value);
        const lines = chunk.split("\n").filter((line) => line.startsWith("data: "));

        for (const line of lines) {
          const data = JSON.parse(line.slice(6));

          if (data.error) {
            throw new Error(data.error);
          }
          if (data.text) {
            fullRoadmap += data.text;
            setRoadmap(fullRoadmap);
          }
          if (data.done) {
            setSuccess(true);
            setError(null);
          }
        }
      }
    } catch (err) {
      throw err;
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setRoadmap(null);

    if (!validateForm()) {
      setError('Please fix the errors below before submitting.');
      return;
    }

    setIsLoading(true);

    try {
      await submitForm();
    } catch (err) {
      const errorMsg = err instanceof Error ? err.message : "Unexpected error occurred";
      setError(errorMsg);
    } finally {
      setIsLoading(false);
    }
  };

  // Show roadmap result screen (hide form)
  if (roadmap) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center p-8">
        <div className="w-full max-w-4xl">
          {/* Header */}
          <div className="bg-white rounded-lg shadow p-8 mb-6">
            <div className="flex justify-between items-start mb-6">
              <div>
                <h1 className="text-4xl font-bold text-gray-900 mb-2">
                  {challenge}
                </h1>
                <p className="text-gray-600">
                  {timeframe} months • {learningStyle} learning style
                </p>
              </div>
              <button
                onClick={logout}
                className="text-sm text-red-600 hover:text-red-700 font-medium"
              >
                Logout
              </button>
            </div>

            {/* Metadata */}
            <div className="bg-gray-50 p-4 rounded-md mb-6">
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
                <div>
                  <p className="text-gray-600">Your Name</p>
                  <p className="font-medium text-gray-900">{name}</p>
                </div>
                <div>
                  <p className="text-gray-600">Experience Level</p>
                  <p className="font-medium text-gray-900">{experienceLevel}</p>
                </div>
                <div>
                  <p className="text-gray-600">Weekly Time</p>
                  <p className="font-medium text-gray-900">{weeklyTime} hours</p>
                </div>
                <div>
                  <p className="text-gray-600">Learning Style</p>
                  <p className="font-medium text-gray-900">{learningStyle}</p>
                </div>
              </div>
            </div>
          </div>

          {/* Formatted Roadmap using RoadmapRenderer */}
          <RoadmapRenderer content={roadmap} learningStyle={learningStyle} />

          {/* Success Message & Action Buttons */}
          {success && (
            <div className="mt-6 space-y-4">
              <div className="rounded-md bg-green-50 p-4 border border-green-200">
                <p className="text-sm font-medium text-green-800">
                  ✓ Roadmap generated successfully and saved to your dashboard!
                </p>
              </div>

              <div className="flex gap-3">
                <button
                  onClick={() => router.push("/")}
                  className="flex-1 px-6 py-3 bg-indigo-600 text-white rounded-md hover:bg-indigo-700 font-medium text-lg transition"
                >
                  View in Dashboard
                </button>
                <button
                  onClick={() => {
                    setRoadmap(null);
                    setSuccess(false);
                    setChallenge("");
                    setName("");
                    setError(null);
                  }}
                  className="px-6 py-3 bg-gray-200 text-gray-900 rounded-md hover:bg-gray-300 font-medium text-lg transition"
                >
                  Create Another
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    );
  }

  // Show form (default state)
  return (
    <div className="flex flex-col items-center justify-center min-h-screen p-8 bg-gray-50">
      <div className="w-full max-w-2xl">
        <div className="flex justify-between items-start mb-8">
          <div>
            <h1 className="text-4xl font-bold mb-2 text-gray-900">GURIQ Roadmap</h1>
            <p className="text-gray-600">Answer a few questions to get your personalized roadmap</p>
          </div>
          <button
            onClick={logout}
            className="text-sm text-red-600 hover:text-red-700 font-medium"
          >
            Logout
          </button>
        </div>
        
        <form onSubmit={handleSubmit} className="bg-white rounded-lg shadow p-8 space-y-6">
          
          <div>
            <label htmlFor="name" className="block text-sm font-medium text-gray-900">
              Your name <span className="text-red-500">*</span>
            </label>
            <input
              id="name"
              type="text"
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                if (validationErrors.name) {
                  setValidationErrors({ ...validationErrors, name: '' });
                }
              }}
              placeholder="e.g., Bhavesh"
              className={`mt-2 block w-full rounded-md border-0 py-2 px-3 text-gray-900 shadow-sm ring-1 focus:ring-2 focus:ring-indigo-600 transition ${
                validationErrors.name ? 'ring-red-500 focus:ring-red-500' : 'ring-gray-300'
              }`}
            />
            {validationErrors.name && (
              <p className="mt-1 text-sm text-red-600">{validationErrors.name}</p>
            )}
          </div>

          <div>
            <label htmlFor="challenge" className="block text-sm font-medium text-gray-900">
              Main life challenge or goal <span className="text-red-500">*</span>
            </label>
            <input
              id="challenge"
              type="text"
              value={challenge}
              onChange={(e) => {
                setChallenge(e.target.value);
                if (validationErrors.challenge) {
                  setValidationErrors({ ...validationErrors, challenge: '' });
                }
              }}
              placeholder="e.g., Learn AI and launch a career in it"
              className={`mt-2 block w-full rounded-md border-0 py-2 px-3 text-gray-900 shadow-sm ring-1 focus:ring-2 focus:ring-indigo-600 transition ${
                validationErrors.challenge ? 'ring-red-500 focus:ring-red-500' : 'ring-gray-300'
              }`}
            />
            {validationErrors.challenge && (
              <p className="mt-1 text-sm text-red-600">{validationErrors.challenge}</p>
            )}
          </div>

          <div>
            <label htmlFor="timeframe" className="block text-sm font-medium text-gray-900">
              How long do you have?
            </label>
            <select
              id="timeframe"
              value={timeframe}
              onChange={(e) => setTimeframe(e.target.value)}
              className="mt-2 block w-full rounded-md border-0 py-2 px-3 text-gray-900 shadow-sm ring-1 ring-gray-300 focus:ring-2 focus:ring-indigo-600"
            >
              <option value="3">3 months</option>
              <option value="6">6 months</option>
              <option value="12">12 months</option>
            </select>
          </div>

          <div>
            <label htmlFor="weeklyTime" className="block text-sm font-medium text-gray-900">
              Weekly time available
            </label>
            <select
              id="weeklyTime"
              value={weeklyTime}
              onChange={(e) => setWeeklyTime(e.target.value)}
              className="mt-2 block w-full rounded-md border-0 py-2 px-3 text-gray-900 shadow-sm ring-1 ring-gray-300 focus:ring-2 focus:ring-indigo-600"
            >
              <option value="5-10">5-10 hours</option>
              <option value="10-20">10-20 hours</option>
              <option value="20+">20+ hours</option>
            </select>
          </div>

          <div>
            <label htmlFor="experienceLevel" className="block text-sm font-medium text-gray-900">
              Experience level
            </label>
            <select
              id="experienceLevel"
              value={experienceLevel}
              onChange={(e) => setExperienceLevel(e.target.value)}
              className="mt-2 block w-full rounded-md border-0 py-2 px-3 text-gray-900 shadow-sm ring-1 ring-gray-300 focus:ring-2 focus:ring-indigo-600"
            >
              <option value="Beginner">Beginner</option>
              <option value="Intermediate">Intermediate</option>
              <option value="Advanced">Advanced</option>
            </select>
          </div>

          <div>
            <label htmlFor="learningStyle" className="block text-sm font-medium text-gray-900">
              Learning style
            </label>
            <select
              id="learningStyle"
              value={learningStyle}
              onChange={(e) => setLearningStyle(e.target.value)}
              className="mt-2 block w-full rounded-md border-0 py-2 px-3 text-gray-900 shadow-sm ring-1 ring-gray-300 focus:ring-2 focus:ring-indigo-600"
            >
              <option value="Visual">Visual (tables, structured)</option>
              <option value="Reading">Reading (detailed prose)</option>
              <option value="Hands-on">Hands-on (interactive checklist)</option>
              <option value="Mixed">Mixed (combination of all)</option>
            </select>
          </div>

          <button
            type="submit"
            disabled={isLoading}
            className="w-full rounded-md bg-indigo-600 py-2.5 text-white font-semibold hover:bg-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed transition flex items-center justify-center gap-2"
          >
            {isLoading ? (
              <>
                <span className="inline-block w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"></span>
                Generating your roadmap...
              </>
            ) : (
              "Generate My Roadmap"
            )}
          </button>
        </form>

        {error && Object.keys(validationErrors).length > 0 && (
          <div className="mt-6 rounded-md bg-yellow-50 p-4 border border-yellow-200">
            <p className="text-sm font-medium text-yellow-800">{error}</p>
          </div>
        )}

        {error && Object.keys(validationErrors).length === 0 && (
          <div className="mt-6 rounded-md bg-red-50 p-4 border border-red-200">
            <p className="font-medium text-red-700">Something went wrong</p>
            <p className="text-sm text-red-600 mt-1">{error}</p>
          </div>
        )}
      </div>
    </div>
  );
};

export default OnboardingForm;