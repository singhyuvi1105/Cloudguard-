"use client";

import * as React from "react";
import Link from "next/link";
import { Building2, Plus, ScrollText, Shield, Users } from "lucide-react";
import { toast } from "sonner";
import {
  EmptyState,
  PageHeader,
  PhaseNoticeBanner,
} from "@/components/shared/state-views";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAuth } from "@/hooks/use-auth";
import { ApiClientError, apiRequest } from "@/lib/api-client";

interface MemberRow {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: "admin" | "finance_manager" | "viewer";
  status: string;
}

interface TeamRow {
  id: string;
  name: string;
  cost_center_code: string | null;
}

interface ProjectRow {
  id: string;
  name: string;
  environment: string;
  team_id: string | null;
}

interface AuditRow {
  id: string;
  action: string;
  entity_type: string;
  request_id: string | null;
  created_at: string;
}

export default function SettingsPage() {
  const { me, setMe } = useAuth();
  const isAdmin = me?.role === "admin";
  const canManageAlloc = me?.role === "admin" || me?.role === "finance_manager";

  const [orgName, setOrgName] = React.useState("");
  const [currency, setCurrency] = React.useState("USD");
  const [minImpact, setMinImpact] = React.useState("25");
  const [members, setMembers] = React.useState<MemberRow[]>([]);
  const [teams, setTeams] = React.useState<TeamRow[]>([]);
  const [projects, setProjects] = React.useState<ProjectRow[]>([]);
  const [auditLogs, setAuditLogs] = React.useState<AuditRow[]>([]);
  const [newTeamName, setNewTeamName] = React.useState("");
  const [newProjectName, setNewProjectName] = React.useState("");

  const loadData = React.useCallback(async () => {
    if (!me) return;
    setOrgName(me.organization.name);
    setCurrency(me.organization.default_currency);
    setMinImpact(String(me.organization.anomaly_min_impact));
    try {
      const [t, p] = await Promise.all([
        apiRequest<TeamRow[]>("/teams"),
        apiRequest<ProjectRow[]>("/projects"),
      ]);
      setTeams(t);
      setProjects(p);
      if (me.role === "admin") {
        const [m, logs] = await Promise.all([
          apiRequest<MemberRow[]>("/org/members"),
          apiRequest<AuditRow[]>("/audit-logs?limit=30"),
        ]);
        setMembers(m);
        setAuditLogs(logs);
      }
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to load settings.");
    }
  }, [me]);

  React.useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleSaveOrg = async () => {
    if (!me || !isAdmin) return;
    try {
      const updatedOrg = await apiRequest<typeof me.organization>("/org", {
        method: "PATCH",
        body: JSON.stringify({
          name: orgName.trim(),
          default_currency: currency.trim().toUpperCase(),
          anomaly_min_impact: Number(minImpact),
        }),
      });
      setMe({ ...me, organization: updatedOrg });
      toast.success("Organization settings saved.");
      void loadData();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to save settings.");
    }
  };

  const handleCreateTeam = async () => {
    if (!newTeamName.trim()) return;
    try {
      await apiRequest<TeamRow>("/teams", {
        method: "POST",
        body: JSON.stringify({ name: newTeamName.trim() }),
      });
      setNewTeamName("");
      toast.success("Team created.");
      void loadData();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to create team.");
    }
  };

  const handleCreateProject = async () => {
    if (!newProjectName.trim()) return;
    try {
      await apiRequest<ProjectRow>("/projects", {
        method: "POST",
        body: JSON.stringify({ name: newProjectName.trim(), environment: "prod" }),
      });
      setNewProjectName("");
      toast.success("Project created.");
      void loadData();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to create project.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Organization Settings"
        description="Manage tenant preferences, RBAC members, team/project allocation, and immutable audit logs."
        badge={me ? `${me.role.replace("_", " ")}` : "Sign in required"}
      />

      {!me ? (
        <EmptyState
          icon={Shield}
          title="Sign in to manage organization settings"
          description="Members, teams, projects, and audit logs are strictly tenant-isolated and protected by server-side RBAC."
          action={
            <Button size="sm" asChild>
              <Link href="/login">Sign In</Link>
            </Button>
          }
        />
      ) : (
        <>
          <PhaseNoticeBanner
            phase="RBAC & Multi-Tenant Governance"
            message="Organization mutations require Admin. Team & project rules allow Admin or Finance Manager. Every change writes an append-only audit log entry."
          />

          <Tabs defaultValue="organization">
            <TabsList className="flex h-auto flex-wrap justify-start gap-1">
              <TabsTrigger value="organization">
                <Building2 className="mr-1.5 h-3.5 w-3.5" />
                Organization
              </TabsTrigger>
              <TabsTrigger value="members">
                <Users className="mr-1.5 h-3.5 w-3.5" />
                Members ({members.length})
              </TabsTrigger>
              <TabsTrigger value="teams">
                <Shield className="mr-1.5 h-3.5 w-3.5" />
                Teams & Projects
              </TabsTrigger>
              <TabsTrigger value="audit">
                <ScrollText className="mr-1.5 h-3.5 w-3.5" />
                Audit Log ({auditLogs.length})
              </TabsTrigger>
            </TabsList>

            <TabsContent value="organization">
              <Card className="max-w-2xl">
                <CardHeader>
                  <CardTitle>General Preferences</CardTitle>
                  <CardDescription>
                    Default display currency and anomaly materiality floor.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-1.5">
                    <Label htmlFor="orgName">Organization Name</Label>
                    <Input
                      id="orgName"
                      disabled={!isAdmin}
                      value={orgName}
                      onChange={(e) => setOrgName(e.target.value)}
                    />
                  </div>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <Label htmlFor="currency">Default Currency</Label>
                      <Input
                        id="currency"
                        disabled={!isAdmin}
                        maxLength={3}
                        value={currency}
                        onChange={(e) => setCurrency(e.target.value)}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="minImpact">Anomaly Min Impact (USD)</Label>
                      <Input
                        id="minImpact"
                        type="number"
                        disabled={!isAdmin}
                        value={minImpact}
                        onChange={(e) => setMinImpact(e.target.value)}
                      />
                    </div>
                  </div>
                  <Button size="sm" disabled={!isAdmin} onClick={handleSaveOrg}>
                    Save Preferences
                  </Button>
                </CardContent>
              </Card>
            </TabsContent>

            <TabsContent value="members" className="space-y-4">
              {!isAdmin ? (
                <EmptyState
                  icon={Users}
                  title="Admin role required"
                  description="Only Organization Admins can view or manage RBAC memberships."
                />
              ) : (
                <div className="overflow-x-auto rounded-xl border border-border bg-card">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground">
                      <tr>
                        <th className="px-4 py-3 font-medium">Name</th>
                        <th className="px-4 py-3 font-medium">Email</th>
                        <th className="px-4 py-3 font-medium">Role</th>
                        <th className="px-4 py-3 font-medium">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {members.map((m) => (
                        <tr key={m.id}>
                          <td className="px-4 py-3 font-medium">{m.full_name}</td>
                          <td className="px-4 py-3 text-muted-foreground">{m.email}</td>
                          <td className="px-4 py-3">
                            <Badge variant="secondary" className="capitalize">
                              {m.role.replace("_", " ")}
                            </Badge>
                          </td>
                          <td className="px-4 py-3">
                            <Badge variant={m.status === "active" ? "success" : "muted"}>
                              {m.status}
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </TabsContent>

            <TabsContent value="teams" className="space-y-5">
              <div className="grid gap-5 lg:grid-cols-2">
                <Card>
                  <CardHeader>
                    <CardTitle className="text-base">Teams</CardTitle>
                    <CardDescription>Cost-center ownership groups.</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {canManageAlloc ? (
                      <div className="flex gap-2">
                        <Input
                          placeholder="e.g., Platform"
                          value={newTeamName}
                          onChange={(e) => setNewTeamName(e.target.value)}
                        />
                        <Button size="sm" onClick={handleCreateTeam}>
                          <Plus className="h-4 w-4" />
                          Add
                        </Button>
                      </div>
                    ) : null}
                    {teams.length === 0 ? (
                      <p className="text-xs text-muted-foreground">No teams created yet.</p>
                    ) : (
                      <ul className="space-y-2">
                        {teams.map((t) => (
                          <li
                            key={t.id}
                            className="flex items-center justify-between rounded-lg border border-border px-3 py-2 text-sm"
                          >
                            <span>{t.name}</span>
                            <Badge variant="outline">{t.cost_center_code ?? "No CC"}</Badge>
                          </li>
                        ))}
                      </ul>
                    )}
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle className="text-base">Projects</CardTitle>
                    <CardDescription>Tag-matched workload allocations.</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {canManageAlloc ? (
                      <div className="flex gap-2">
                        <Input
                          placeholder="e.g., Core API"
                          value={newProjectName}
                          onChange={(e) => setNewProjectName(e.target.value)}
                        />
                        <Button size="sm" onClick={handleCreateProject}>
                          <Plus className="h-4 w-4" />
                          Add
                        </Button>
                      </div>
                    ) : null}
                    {projects.length === 0 ? (
                      <p className="text-xs text-muted-foreground">No projects created yet.</p>
                    ) : (
                      <ul className="space-y-2">
                        {projects.map((p) => (
                          <li
                            key={p.id}
                            className="flex items-center justify-between rounded-lg border border-border px-3 py-2 text-sm"
                          >
                            <span>{p.name}</span>
                            <Badge variant="secondary">{p.environment}</Badge>
                          </li>
                        ))}
                      </ul>
                    )}
                  </CardContent>
                </Card>
              </div>
            </TabsContent>

            <TabsContent value="audit">
              {!isAdmin ? (
                <EmptyState
                  icon={ScrollText}
                  title="Admin role required"
                  description="Only Organization Admins can inspect security audit logs."
                />
              ) : auditLogs.length === 0 ? (
                <EmptyState
                  icon={ScrollText}
                  title="No audit events yet"
                  description="Authentication, RBAC, and configuration changes appear here."
                />
              ) : (
                <div className="overflow-x-auto rounded-xl border border-border bg-card">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-border bg-muted/40 text-muted-foreground">
                      <tr>
                        <th className="px-4 py-3 font-medium">Action</th>
                        <th className="px-4 py-3 font-medium">Entity</th>
                        <th className="px-4 py-3 font-medium">Request ID</th>
                        <th className="px-4 py-3 font-medium">Timestamp</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {auditLogs.map((log) => (
                        <tr key={log.id}>
                          <td className="px-4 py-2.5 font-mono font-medium">{log.action}</td>
                          <td className="px-4 py-2.5 text-muted-foreground">{log.entity_type}</td>
                          <td className="px-4 py-2.5 font-mono text-muted-foreground">
                            {log.request_id ?? "—"}
                          </td>
                          <td className="px-4 py-2.5 tabular-nums text-muted-foreground">
                            {new Date(log.created_at).toLocaleString()}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </TabsContent>
          </Tabs>
        </>
      )}
    </div>
  );
}
