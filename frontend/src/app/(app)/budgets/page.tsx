"use client";

import * as React from "react";
import Link from "next/link";
import { BellRing, Plus, RefreshCw, Trash2, Wallet } from "lucide-react";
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
import { Progress } from "@/components/ui/progress";
import { useAuth } from "@/hooks/use-auth";
import { useDatasetScope } from "@/hooks/use-dataset-scope";
import { ApiClientError, apiRequest } from "@/lib/api-client";
import { formatCurrency } from "@/lib/formatters";

interface BudgetRow {
  id: string;
  name: string;
  scope_type: string;
  scope_value: string | null;
  monthly_limit: number;
  current_spend: number;
  utilization_pct: number;
  thresholds_pct: number[];
}

export default function BudgetsPage() {
  const { scope } = useDatasetScope();
  const { me } = useAuth();
  const [name, setName] = React.useState("");
  const [limit, setLimit] = React.useState("5000");
  const [budgets, setBudgets] = React.useState<BudgetRow[]>([]);

  const canWrite = me && (me.role === "admin" || me.role === "finance_manager");

  const loadBudgets = React.useCallback(async () => {
    if (!me) return;
    try {
      const list = await apiRequest<BudgetRow[]>(`/budgets?dataset_scope=${scope}`);
      setBudgets(list);
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to load budgets.");
    }
  }, [me, scope]);

  React.useEffect(() => {
    void loadBudgets();
  }, [loadBudgets]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || Number(limit) <= 0) {
      toast.error("Provide a budget name and a positive monthly limit.");
      return;
    }
    try {
      await apiRequest<BudgetRow>("/budgets", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          monthly_limit: Number(limit),
          thresholds_pct: [50, 75, 90, 100],
          dataset_scope: scope,
        }),
      });
      setName("");
      toast.success("Budget created & thresholds evaluated.");
      await loadBudgets();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to create budget.");
    }
  };

  const handleEvaluate = async () => {
    try {
      const res = await apiRequest<{ new_alerts_triggered: number }>(
        `/budgets/evaluate?dataset_scope=${scope}`,
        { method: "POST" }
      );
      toast.success(`Evaluation complete: ${res.new_alerts_triggered} new alert(s).`);
      await loadBudgets();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Evaluation failed.");
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await apiRequest<{ status: string }>(`/budgets/${id}`, { method: "DELETE" });
      toast.success("Budget deleted.");
      await loadBudgets();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Delete failed.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Budgets & Threshold Alerts"
        description="Enforce monthly cloud budgets with deduplicated 50%, 75%, 90%, and 100% in-app alerts."
        badge={scope === "demo" ? "Synthetic Demo Scope" : "Live / Imported Scope"}
        actions={
          canWrite ? (
            <Button size="sm" variant="outline" onClick={handleEvaluate}>
              <RefreshCw className="h-4 w-4" />
              Evaluate Thresholds
            </Button>
          ) : null
        }
      />

      <PhaseNoticeBanner
        phase="Deduplicated Alerting"
        message="Each (budget_id, billing_month, threshold_pct) combination triggers at most once so repeated syncs never spam your inbox."
      />

      {!me ? (
        <EmptyState
          icon={Wallet}
          title="Sign in to manage budgets"
          description="Monthly budgets and threshold notifications are tenant-isolated."
          action={
            <Button size="sm" asChild>
              <Link href="/login">Sign In</Link>
            </Button>
          }
        />
      ) : (
        <>
          {canWrite ? (
            <Card className="max-w-2xl">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Plus className="h-4 w-4 text-primary" />
                  Create Monthly Budget
                </CardTitle>
                <CardDescription>
                  Automatically evaluates 50%, 75%, 90%, and 100% thresholds on creation.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleCreate} className="grid gap-4 sm:grid-cols-3 sm:items-end">
                  <div className="space-y-1.5 sm:col-span-1">
                    <Label htmlFor="budgetName">Budget Name</Label>
                    <Input
                      id="budgetName"
                      placeholder="Org Monthly Cap"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="budgetLimit">Monthly Limit (USD)</Label>
                    <Input
                      id="budgetLimit"
                      type="number"
                      min={1}
                      value={limit}
                      onChange={(e) => setLimit(e.target.value)}
                    />
                  </div>
                  <Button type="submit" size="sm" className="h-9">
                    <Plus className="h-4 w-4" />
                    Create Budget
                  </Button>
                </form>
              </CardContent>
            </Card>
          ) : null}

          {budgets.length === 0 ? (
            <EmptyState
              icon={BellRing}
              title="No budgets configured for this scope"
              description="Create a monthly budget above to track live utilization and alert thresholds."
            />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {budgets.map((b) => {
                const variant =
                  b.utilization_pct >= 100
                    ? "destructive"
                    : b.utilization_pct >= 90
                    ? "warning"
                    : b.utilization_pct >= 75
                    ? "default"
                    : "success";
                const barClass =
                  b.utilization_pct >= 100
                    ? "bg-destructive"
                    : b.utilization_pct >= 90
                    ? "bg-warning"
                    : "bg-primary";
                return (
                  <Card key={b.id}>
                    <CardHeader className="flex flex-row items-start justify-between space-y-0 pb-2">
                      <div>
                        <CardTitle className="text-base">{b.name}</CardTitle>
                        <CardDescription className="capitalize">
                          Scope: {b.scope_type}
                        </CardDescription>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge variant={variant}>{b.utilization_pct.toFixed(1)}%</Badge>
                        {canWrite ? (
                          <Button variant="ghost" size="icon" onClick={() => handleDelete(b.id)}>
                            <Trash2 className="h-3.5 w-3.5 text-muted-foreground" />
                          </Button>
                        ) : null}
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      <Progress value={Math.min(100, b.utilization_pct)} indicatorClassName={barClass} />
                      <div className="flex justify-between text-xs text-muted-foreground tabular-nums">
                        <span>MTD Spend: {formatCurrency(b.current_spend)}</span>
                        <span>Limit: {formatCurrency(b.monthly_limit)}</span>
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}
        </>
      )}
    </div>
  );
}
