"use client";

import * as React from "react";
import Link from "next/link";
import { useTheme } from "next-themes";
import { Lock, Monitor, Moon, Sun, UserCircle2 } from "lucide-react";
import { toast } from "sonner";
import { EmptyState, PageHeader } from "@/components/shared/state-views";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth, type MePayload } from "@/hooks/use-auth";
import { ApiClientError, apiRequest } from "@/lib/api-client";
import { cn } from "@/lib/utils";

export default function ProfilePage() {
  const { theme, setTheme } = useTheme();
  const { me, setMe, refreshSession } = useAuth();
  const [mounted, setMounted] = React.useState(false);
  const [fullName, setFullName] = React.useState("");
  const [currentPassword, setCurrentPassword] = React.useState("");
  const [newPassword, setNewPassword] = React.useState("");
  const [saving, setSaving] = React.useState(false);

  React.useEffect(() => {
    setMounted(true);
  }, []);

  React.useEffect(() => {
    if (me) setFullName(me.user.full_name);
  }, [me]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!me) return;
    setSaving(true);
    try {
      const updated = await apiRequest<MePayload>("/profile", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: fullName.trim(),
          theme_preference:
            theme === "light" || theme === "dark" ? theme : "system",
        }),
      });
      setMe(updated);
      toast.success("Profile updated.");
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to update profile.");
    } finally {
      setSaving(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!me) return;
    if (newPassword.length < 8) {
      toast.error("New password must be at least 8 characters.");
      return;
    }
    try {
      await apiRequest<{ status: string }>("/profile/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      setCurrentPassword("");
      setNewPassword("");
      await refreshSession();
      toast.success("Password updated. Other sessions were signed out.");
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to update password.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Profile & Preferences"
        description="Manage your account details, appearance theme, and Argon2id password security."
        badge={me ? me.role.replace("_", " ") : "Not signed in"}
      />

      {!me ? (
        <EmptyState
          icon={UserCircle2}
          title="Sign in to edit your profile"
          description="Theme preference works immediately below. Sign in to sync display name and password changes with the backend."
          action={
            <Button size="sm" asChild>
              <Link href="/login">Sign In</Link>
            </Button>
          }
        />
      ) : null}

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <UserCircle2 className="h-4 w-4 text-primary" />
              Account Details
            </CardTitle>
            <CardDescription>Synced with /api/v1/profile.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSaveProfile} className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="profileName">Display Name</Label>
                <Input
                  id="profileName"
                  disabled={!me}
                  placeholder="Sign in to manage"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="profileEmail">Email Address</Label>
                <Input
                  id="profileEmail"
                  disabled
                  value={me?.user.email ?? "—"}
                />
              </div>
              <Button type="submit" size="sm" disabled={!me || saving}>
                {saving ? "Saving..." : "Update Profile"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Appearance</CardTitle>
            <CardDescription>
              Choose how CLOUDGUARD renders across all FinOps dashboards.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-3 gap-3">
            {[
              { id: "light", label: "Light", icon: Sun },
              { id: "dark", label: "Dark", icon: Moon },
              { id: "system", label: "System", icon: Monitor },
            ].map((opt) => {
              const Icon = opt.icon;
              const active = mounted && theme === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setTheme(opt.id)}
                  className={cn(
                    "flex flex-col items-center gap-2 rounded-lg border p-4 text-xs font-medium transition-colors",
                    active
                      ? "border-primary bg-primary/10 text-primary"
                      : "border-border bg-card text-muted-foreground hover:text-foreground"
                  )}
                >
                  <Icon className="h-5 w-5" />
                  {opt.label}
                </button>
              );
            })}
          </CardContent>
        </Card>
      </div>

      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Lock className="h-4 w-4 text-primary" />
            Password & Security
          </CardTitle>
          <CardDescription>
            Updating your password revokes all active refresh tokens for safety.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleChangePassword} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="currentPw">Current Password</Label>
                <Input
                  id="currentPw"
                  type="password"
                  disabled={!me}
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  placeholder="••••••••"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="newPw">New Password</Label>
                <Input
                  id="newPw"
                  type="password"
                  disabled={!me}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="Min. 8 characters"
                />
              </div>
            </div>
            <Button type="submit" variant="outline" size="sm" disabled={!me}>
              Change Password
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
