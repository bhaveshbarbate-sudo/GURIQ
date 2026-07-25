"use client";

import React, { useState } from 'react';

type AuthMode = 'login' | 'register' | 'form';

const OnboardingForm = () => {
  // Auth state
  const [authMode, setAuthMode] = useState<AuthMode>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [authError, setAuthError] = useState<string | null>(null);
  const [authLoading, setAuthLoading] = useState(false);
  const [token, setToken] = useState<string | null>(null);

  // Form state
  const [challenge, setChallenge] = useState('');
  const [timeframe, setTimeframe] = useState('3');
  const [weeklyTime, setWeeklyTime] = useState('5-10');
  const [experienceLevel, setExperienceLevel] = useState('Beginner');
  const [learningStyle, setLearningStyle] = useState('Visual');
  const [name, setName] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [roadmap, setRoadmap] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Load token from localStorage on mount
  React.useEffect(() => {
    const savedToken = localStorage.getItem('guriq_token');
    if (savedToken) {
      setToken(savedToken);
      setAuthMode('form');
    }
  }, []);

  // Handle register
  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthLoading(true);
    setAuthError(null);

    try {
      const response = await fetch('/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      });

      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || 'Registration failed');
      }

      localStorage.setItem('guriq_token', data.access_token);
      setToken(data.access_token);
      setAuthMode('form');
      setEmail('');
      setPassword('');
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Registration failed');
    } finally {
      setAuthLoading(false);
    }
  };

  // Handle login
  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthLoading(true);
    setAuthError(null);

    try {
      const response = await fetch('/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      });

      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || 'Login failed');
      }

      localStorage.setItem('guriq_token', data.access_token);
      setToken(data.access_token);
      setAuthMode('form');
      setEmail('');
      setPassword('');
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Login failed');
    } finally {
      setAuthLoading(false);
    }
  };

  // Handle logout
  const handleLogout = () => {
    localStorage.removeItem('guriq_token');
    setToken(null);
    setAuthMode('login');
    setChallenge('');
    setName('');
    setRoadmap(null);
  };

  // Handle form submit
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    setError(null);
    setRoadmap(null);

    try {
      const response = await fetch('/roadmap', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`,
        },
        body: JSON.stringify({
          name: name || 'Friend',
          focus_area: challenge,
          timeline: `${timeframe} months`,
          challenge: challenge,
          priority: experienceLevel,
        }),
      });

      if (!response.ok) {
        const body = await response.text();
        throw new Error(`API error: ${response.status} ${body}`);
      }

      const data = await response.json();
      setRoadmap(data.roadmap);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unexpected error');
    } finally {
      setIsLoading(false);
    }
  };

  // Show login/register page
  if (!token) {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen p-8 bg-slate-50">
        <div className="w-full max-w-sm bg-white rounded-lg shadow p-8">
          <h1 className="text-3xl font-bold mb-6 text-center">GURIQ</h1>
          
          {authMode === 'login' ? (
            <>
              <h2 className="text-xl font-semibold mb-4">Login</h2>
              <form onSubmit={handleLogin} className="space-y-4">
                <input
                  type="email"
                  placeholder="Email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
                <input
                  type="password"
                  placeholder="Password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
                <button
                  type="submit"
                  disabled={authLoading}
                  className="w-full bg-blue-600 text-white py-2 rounded-lg hover:bg-blue-700 disabled:opacity-50"
                >
                  {authLoading ? 'Logging in...' : 'Login'}
                </button>
              </form>
              {authError && <p className="text-red-600 text-sm mt-4">{authError}</p>}
              <p className="text-center mt-4 text-sm">
                Don't have an account?{' '}
                <button
                  onClick={() => {
                    setAuthMode('register');
                    setAuthError(null);
                  }}
                  className="text-blue-600 hover:underline"
                >
                  Register
                </button>
              </p>
            </>
          ) : (
            <>
              <h2 className="text-xl font-semibold mb-4">Register</h2>
              <form onSubmit={handleRegister} className="space-y-4">
                <input
                  type="email"
                  placeholder="Email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
                <input
                  type="password"
                  placeholder="Password (min 6 characters)"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  minLength={6}
                  className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
                <button
                  type="submit"
                  disabled={authLoading}
                  className="w-full bg-blue-600 text-white py-2 rounded-lg hover:bg-blue-700 disabled:opacity-50"
                >
                  {authLoading ? 'Registering...' : 'Register'}
                </button>
              </form>
              {authError && <p className="text-red-600 text-sm mt-4">{authError}</p>}
              <p className="text-center mt-4 text-sm">
                Already have an account?{' '}
                <button
                  onClick={() => {
                    setAuthMode('login');
                    setAuthError(null);
                  }}
                  className="text-blue-600 hover:underline"
                >
                  Login
                </button>
              </p>
            </>
          )}
        </div>
      </div>
    );
  }

  // Show onboarding form (authenticated)
  return (
    <div className="flex flex-col items-center justify-center min-h-screen p-8 bg-slate-50">
      <div className="w-full max-w-sm bg-white rounded-lg shadow p-8">
        <div className="flex justify-between items-center mb-6">
          <h1 className="text-3xl font-bold">GURIQ</h1>
          <button
            onClick={handleLogout}
            className="text-sm bg-red-600 text-white px-3 py-1 rounded hover:bg-red-700"
          >
            Logout
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-medium mb-1">Your name</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          <div>
            <label className="block text-sm font-medium mb-1">Main life challenge *</label>
            <input
              type="text"
              value={challenge}
              onChange={(e) => setChallenge(e.target.value)}
              required
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          <div>
            <label className="block text-sm font-medium mb-1">Goal timeframe</label>
            <select
              value={timeframe}
              onChange={(e) => setTimeframe(e.target.value)}
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="3">3 months</option>
              <option value="6">6 months</option>
              <option value="12">12 months</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium mb-1">Weekly time available</label>
            <select
              value={weeklyTime}
              onChange={(e) => setWeeklyTime(e.target.value)}
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="5-10">5-10 hours</option>
              <option value="10-20">10-20 hours</option>
              <option value="20+">20+ hours</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium mb-1">Experience level</label>
            <select
              value={experienceLevel}
              onChange={(e) => setExperienceLevel(e.target.value)}
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="Beginner">Beginner</option>
              <option value="Intermediate">Intermediate</option>
              <option value="Advanced">Advanced</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium mb-1">Learning style</label>
            <select
              value={learningStyle}
              onChange={(e) => setLearningStyle(e.target.value)}
              className="w-full px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="Visual">Visual</option>
              <option value="Reading">Reading</option>
              <option value="Hands-on">Hands-on</option>
              <option value="Mixed">Mixed</option>
            </select>
          </div>

          <button
            type="submit"
            disabled={isLoading || !challenge}
            className="w-full mt-8 rounded-md bg-indigo-600 py-2.5 text-center text-sm font-semibold text-white shadow-sm hover:bg-indigo-500 disabled:opacity-50"
          >
            {isLoading ? 'Generating...' : 'Create Roadmap'}
          </button>
        </form>

        {error && (
          <div className="mt-6 rounded-md bg-red-50 p-4 text-sm text-red-700">
            <p>{error}</p>
            <button
              onClick={() => setError(null)}
              className="mt-2 px-4 py-2 bg-red-600 text-white rounded hover:bg-red-700"
            >
              Retry
            </button>
          </div>
        )}

        {roadmap && (
          <div className="mt-6 rounded-md bg-green-50 p-4 text-sm text-green-800 whitespace-pre-wrap max-h-96 overflow-y-auto">
            {roadmap}
          </div>
        )}
      </div>
    </div>
  );
};

export default OnboardingForm;