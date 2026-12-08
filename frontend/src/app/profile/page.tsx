"use client";

import { Button } from "@/components/ui/button";
import { GrowthScoreCard } from "@/components/ui/GrowthScoreCard";
import { Input } from "@/components/ui/input";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { Textarea } from "@/components/ui/textarea";
import { ProtectedRoute } from "@/components/protected-route";
import { getProfile, getUserProgress, updateProfile } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ProfileResponse, ProfileUpdate, UserProgressResponse } from "@/lib/types";
import { getInitials } from "@/lib/utils";
import { LogOut, Save, User } from "lucide-react";
import { useEffect, useState, useCallback } from "react";

export default function ProfilePage() {
  return (
    <ProtectedRoute>
      <Profile />
    </ProtectedRoute>
  );
}

function Profile() {
  const { user, logout } = useAuth();
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [progressData, setProgressData] = useState<UserProgressResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [form, setForm] = useState<ProfileUpdate>({});

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [profileData, progressData] = await Promise.all([
        getProfile(),
        getUserProgress()
      ]);
      setProfile(profileData);
      setProgressData(progressData);
      setForm({
        name: profileData.name,
        age: profileData.age,
        skills: profileData.skills,
        interests: profileData.interests,
        future_goal: profileData.future_goal,
      });
    } catch (err: any) {
      // 404 means no profile exists yet - create a default one
      if (err.status === 404) {
        const newProfile = await updateProfile({ name: user?.email.split("@")[0] || "Explorer" });
        setProfile(newProfile);
        setProgressData({
          id: null,
          growth_score: 0,
          xp: 0,
          level: 1,
          current_streak: 0,
          longest_streak: 0,
        });
        setForm({
          name: newProfile.name,
          age: newProfile.age,
          skills: newProfile.skills,
          interests: newProfile.interests,
          future_goal: newProfile.future_goal,
        });
      } else {
        throw err;
      }
    } finally {
      setLoading(false);
    }
  }, [user?.email]);

  useEffect(() => {
    // Initial data fetch on mount is the standard React pattern for client components.
    // The load function calls setState, but this is intentional for one-time data loading.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, [load]);

  async function handleSave() {
    setSaving(true);
    setSaved(false);
    try {
      const data = await updateProfile(form);
      setProfile(data);
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="grid min-h-[50vh] place-items-center">
        <LoadingSpinner size="lg" label="Loading profile…" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">Profile & settings</h1>
          <p className="text-sm text-slate-500">Manage your account and preferences.</p>
        </div>
        <Button variant="danger" onClick={() => logout()} leftIcon={<LogOut size={16} />}>
          Log out
        </Button>
      </header>

      {progressData && (
        <div className="mt-8">
          <GrowthScoreCard
            score={progressData.growth_score}
            level={progressData.level}
            streak={progressData.current_streak}
          />
        </div>
      )}

      <div className="qm-surface p-6">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-14 w-14 items-center justify-center rounded-full bg-mist text-lg font-bold text-primary">
              {getInitials(profile?.name || user?.email)}
            </div>
            <div>
              <h2 className="text-base font-semibold text-slate-900">{profile?.name || "Explorer"}</h2>
              <p className="text-sm text-slate-500">{user?.email}</p>
            </div>
          </div>
          <div className="flex items-center gap-3 pt-2 sm:pt-0">
            <Button onClick={handleSave} isLoading={saving} leftIcon={<Save size={16} />}>
              Save changes
            </Button>
            {saved && <span className="text-sm text-emerald-700">Saved.</span>}
          </div>
        </div>

        <div className="mt-6 grid gap-5 sm:grid-cols-2">
          <Input
            label="Name"
            value={form.name ?? ""}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
          />
          <Input
            label="Age"
            type="number"
            value={form.age ?? ""}
            onChange={(e) => setForm((f) => ({ ...f, age: parseInt(e.target.value) || null }))}
          />
        </div>

        <div className="mt-5">
          <Input
            label="Future Goal"
            value={form.future_goal ?? ""}
            onChange={(e) => setForm((f) => ({ ...f, future_goal: e.target.value }))}
            placeholder="Your long-term objective"
          />
        </div>

        <div className="mt-5 grid gap-5 sm:grid-cols-2">
          <Input
            label="Skills (comma separated)"
            value={form.skills ?? ""}
            onChange={(e) =>
              setForm((f) => ({
                ...f,
                skills: e.target.value,
              }))
            }
            placeholder="Python, React, etc."
          />
          <Input
            label="Interests (comma separated)"
            value={form.interests ?? ""}
            onChange={(e) =>
              setForm((f) => ({
                ...f,
                interests: e.target.value,
              }))
            }
            placeholder="Design, AI, writing..."
          />
        </div>
      </div>

      <div className="qm-surface p-6">
        <div className="mb-4 flex items-center gap-2">
          <User size={18} className="text-slate-700" />
          <h2 className="text-base font-semibold text-slate-900">Account</h2>
        </div>
        <p className="mb-3 text-sm text-slate-500">Basic account information from GURIQ.</p>
        <div className="space-y-2 text-sm">
          <p>
            <span className="text-slate-500">Email:</span> {user?.email}
          </p>
          <p>
            <span className="text-slate-500">User ID:</span> {user?.id}
          </p>
        </div>
      </div>
    </div>
  );
}