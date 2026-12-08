"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ErrorState } from "@/components/ui/error-state";
import { ProtectedRoute } from "@/components/protected-route";
import { getProfile, updateProfile } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ProfileResponse, ProfileUpdate } from "@/lib/types";
import { useState, useEffect, useCallback } from "react";
import { User, Bell, Shield, Moon, Palette, Save, CheckCircle2 } from "lucide-react";
import { cn } from "@/lib/utils";

export default function SettingsPage() {
  return (
    <ProtectedRoute>
      <Settings />
    </ProtectedRoute>
  );
}

function Settings() {
  const { user } = useAuth();
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  const [formData, setFormData] = useState<ProfileUpdate>({
    name: "",
    age: undefined,
    skills: "",
    interests: "",
    future_goal: "",
  });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getProfile();
      setProfile(data);
      setFormData({
        name: data.name || "",
        age: data.age || undefined,
        skills: data.skills || "",
        interests: data.interests || "",
        future_goal: data.future_goal || "",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load profile.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleSave = async () => {
    setSaving(true);
    setSaved(false);
    try {
      await updateProfile(formData);
      setSaved(true);
      setTimeout(() => setSaved(false), 3000);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile.");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="grid min-h-[50vh] place-items-center">
        <LoadingSpinner size="lg" label="Loading settings…" />
      </div>
    );
  }

  if (error) {
    return <ErrorState title="Settings unavailable" message={error} onRetry={load} />;
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold tracking-tight text-deep-forest">Settings</h1>
        <p className="text-sm text-secondary mt-1">Manage your account and preferences</p>
      </header>

      {saved && (
        <div className="flex items-center gap-2 px-4 py-3 rounded-lg bg-success/10 text-success text-sm">
          <CheckCircle2 className="h-4 w-4" />
          Changes saved successfully
        </div>
      )}

      {/* Profile Section */}
      <section className="space-y-6">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-deep-forest">
          <User className="h-5 w-5 text-primary" />
          Profile
        </h2>
        <Card>
          <CardContent className="p-6 space-y-5">
            <Input
              label="Display Name"
              placeholder="Your name"
              value={formData.name || ""}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
            />
            <Input
              label="Age"
              type="number"
              placeholder="Your age"
              value={formData.age !== null && formData.age !== undefined ? formData.age.toString() : ""}
              onChange={(e) => setFormData({ ...formData, age: e.target.value ? parseInt(e.target.value) : null })}
              inputSize="md"
            />
            <Input
              label="Skills"
              placeholder="e.g., JavaScript, React, TypeScript, Design"
              value={formData.skills || ""}
              onChange={(e) => setFormData({ ...formData, skills: e.target.value })}
            />
            <Input
              label="Interests"
              placeholder="e.g., AI, Web Development, Product Management"
              value={formData.interests || ""}
              onChange={(e) => setFormData({ ...formData, interests: e.target.value })}
            />
            <Input
              label="Future Goal"
              placeholder="e.g., Become a Senior Full-Stack Engineer"
              value={formData.future_goal || ""}
              onChange={(e) => setFormData({ ...formData, future_goal: e.target.value })}
            />
            <Button onClick={handleSave} isLoading={saving} leftIcon={<Save className="h-4 w-4" />}>
              {saving ? "Saving..." : "Save Changes"}
            </Button>
          </CardContent>
        </Card>
      </section>

      {/* Notifications Section */}
      <section className="space-y-6">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-deep-forest">
          <Bell className="h-5 w-5 text-primary" />
          Notifications
        </h2>
        <Card>
          <CardContent className="p-6 space-y-4">
            <NotificationToggle
              label="Email notifications"
              description="Receive email updates about your progress and Nova insights"
              defaultChecked={true}
            />
            <NotificationToggle
              label="Mission reminders"
              description="Get daily reminders for your missions"
              defaultChecked={true}
            />
            <NotificationToggle
              label="Weekly progress summary"
              description="Receive a weekly summary of your growth"
              defaultChecked={true}
            />
            <NotificationToggle
              label="Nova proactive tips"
              description="Allow Nova to send proactive suggestions"
              defaultChecked={false}
            />
          </CardContent>
        </Card>
      </section>

      {/* Privacy & Security Section */}
      <section className="space-y-6">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-deep-forest">
          <Shield className="h-5 w-5 text-primary" />
          Privacy & Security
        </h2>
        <Card>
          <CardContent className="p-6 space-y-4">
            <PrivacyItem
              icon={Moon}
              label="Dark mode"
              description="Use dark theme (follows system preference)"
              comingSoon={true}
            />
            <PrivacyItem
              icon={Palette}
              label="Theme color"
              description="Customize accent colors"
              comingSoon={true}
            />
            <PrivacyItem
              icon={Shield}
              label="Two-factor authentication"
              description="Add an extra layer of security to your account"
              comingSoon={true}
            />
            <PrivacyItem
              icon={Shield}
              label="Data export"
              description="Download all your data in JSON format"
              comingSoon={true}
            />
            <PrivacyItem
              icon={Shield}
              label="Delete account"
              description="Permanently delete your account and all data"
              destructive={true}
              comingSoon={true}
            />
          </CardContent>
        </Card>
      </section>

      {/* About Section */}
      <section className="space-y-6 pt-4 border-t border-border">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-deep-forest">
          About
        </h2>
        <Card>
          <CardContent className="p-6 space-y-3">
            <div className="flex items-center justify-between py-2 border-b border-border">
              <span className="text-secondary">Version</span>
              <span className="font-mono text-deep-forest">1.0.0</span>
            </div>
            <div className="flex items-center justify-between py-2 border-b border-border">
              <span className="text-secondary">Environment</span>
              <span className="font-mono text-deep-forest">Production</span>
            </div>
            <div className="flex items-center justify-between py-2">
              <span className="text-secondary">API Endpoint</span>
              <span className="font-mono text-deep-forest text-xs truncate max-w-[200px]">
                {process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}
              </span>
            </div>
          </CardContent>
        </Card>
      </section>
    </div>
  );
}

function NotificationToggle({ label, description, defaultChecked }: { label: string; description: string; defaultChecked?: boolean }) {
  const [checked, setChecked] = useState(defaultChecked ?? false);
  return (
    <label className="flex items-center justify-between cursor-pointer">
      <div className="flex-1">
        <p className="font-medium text-deep-forest">{label}</p>
        <p className="text-sm text-secondary">{description}</p>
      </div>
      <button
        type="button"
        onClick={() => setChecked(!checked)}
        className={cn(
          "relative inline-flex h-6 w-11 flex-shrink-0 items-center rounded-full border-2 transition-colors",
          checked ? "bg-primary border-primary" : "bg-muted border-border"
        )}
        role="switch"
        aria-checked={checked}
      >
        <span
          className={cn(
            "inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform",
            checked ? "translate-x-5" : "translate-x-0"
          )}
        />
      </button>
    </label>
  );
}

function PrivacyItem({ icon: Icon, label, description, comingSoon, destructive }: {
  icon: React.ElementType;
  label: string;
  description: string;
  comingSoon?: boolean;
  destructive?: boolean;
}) {
  return (
    <div className="flex items-center justify-between py-3 border-b border-border last:border-0">
      <div className="flex items-center gap-3">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-muted text-secondary">
          <Icon className="h-5 w-5" />
        </div>
        <div>
          <p className={cn("font-medium text-deep-forest", destructive && "text-danger")}>{label}</p>
          <p className="text-sm text-secondary">{description}</p>
        </div>
      </div>
      {comingSoon && (
        <span className="px-2.5 py-1 text-xs font-medium text-secondary bg-muted rounded-full">
          Coming soon
        </span>
      )}
      {destructive && !comingSoon && (
        <Button variant="danger" size="sm">
          Delete account
        </Button>
      )}
    </div>
  );
}