"use client";

import * as React from "react";
import Link from "next/link";
import {
  Activity,
  CloudUpload,
  DollarSign,
  FlaskConical,
  Lightbulb,
  Loader2,
  Wallet,
} from "lucide-react";
import { toast } from "sonner";
import { BreakdownBarChart, type BreakdownDatum } from "@/components/charts/breakdown-bar-chart";
import { ChartFrame } from "@/components/charts/chart-frame";
import { SpendAreaChart, type SpendPoint } from "@/components/charts/spend-area-chart";
import {
  EmptyState,
  MetricCard,
  PageHeader,
  PhaseNoticeBanner,
} from "@/components/shared/state-views";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAuth } from "@/hooks/use-auth";
import { useDatasetScope } from "@/hooks/use-dataset-scope";
import { ApiClientError, apiRequest } from "@/lib/api-client";
import { formatCurrency, formatPercent } from "@/lib/formatters";
import type { ViewState } from "@/types";

interface SummaryData {
  dataset_scope: "real" | "demo";
  period_start: string;
  period_end: string;
  total_spend: number;
  prior_period_spend: number;
  delta_pct: number | null;
  daily_avg: number;
  mtd_spend: number;
  active_anomalies: number;
  estimated_monthly_savings: number | null;
  budget_utilization_pct: number | null;
  record_count: number;
  provider_count: number;
  has_data: boolean;
}

interface TrendData {
  points: { period: string; cost: number }[];
}

interface BreakdownData {
  total_spend: number;
  by_provider: BreakdownDatum[];
  by_service: BreakdownDatum[];
}

export default function DashboardPage() {
  const { scope } = useDatasetScope();
  const { me, isLoading: authLoading } = useAuth();
  const [granularity, setGranularity] = React.useState<"daily" | "weekly" | "monthly">("daily");
  const [days, setDays] = React.useState<30 | 90 | 180>(30);
  const [viewState, setViewState] = React.useState<ViewState>("empty");
  const [summary, setSummary] = React.useState<SummaryData | null>(null);
  const [trend, setTrend] = React.useState<SpendPoint[]>([]);
  const [byProvider, setByProvider] = React.useState<BreakdownDatum[]>([]);
  const [byService, setByService] = React.useState<BreakdownDatum[]>([]);
  const [seeding, setSeeding] = React.useState(false);

  const loadDashboard = React.useCallback(async () => {
    if (!me) {
      setViewState("empty");
      return;
    }
    setViewState("loading");
    try {
      const [sum, tr, brk] = await Promise.all([
        apiRequest<SummaryData>(`/dashboard/summary?dataset_scope=${scope}&days=${days}`),
        apiRequest<TrendData>(
          `/dashboard/spend-trend?dataset_scope=${scope}&days=${days}&granularity=${granularity}`
        ),
        apiRequest<BreakdownData>(`/dashboard/breakdown?dataset_scope=${scope}&days=${days}&top_n=8`),
      ]);
      setSummary(sum);
      setTrend(tr.points.map((p) => ({ date: p.period.slice(5), cost: p.cost })));
      setByProvider(
        brk.by_provider.map((b) => ({ ...b, name: b.name.toUpperCase() }))
      );
      setByService(brk.by_service);
      setViewState(sum.has_data ? "ready" : "empty");
    } catch (err) {
      setViewState("error");
      toast.error(err instanceof ApiClientError ? err.message : "Failed to load dashboard data.");
    }
  }, [me, scope, days, granularity]);

  React.useEffect(() => {
    if (!authLoading) {
      void loadDashboard();
    }
  }, [authLoading, loadDashboard]);

  const handleSeedDemo = async () => {
    setSeeding(true);
    try {
      const res = await apiRequest<{ message: string }>("/demo/seed", { method: "POST" });
      toast.success("Synthetic 180-day dataset seeded!", { description: res.message });
      await loadDashboard();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to seed demo dataset.");
    } finally {
      setSeeding(false);
    }
  };

  const canSeed = me && (me.role === "admin" || me.role === "finance_manager");
  const isLoading = authLoading || viewState === "loading";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Executive Dashboard"
        description="Unified multi-cloud expenditure, budget pacing, anomaly status, and optimization summary."
        badge={scope === "demo" ? "Synthetic Demo Scope" : "Live / Imported Scope"}
        actions={
          <>
            <div className="flex items-center gap-1 rounded-lg border border-border bg-card p-1">
              {([30, 90, 180] as const).map((windowDays) => (
                <button
                  key={windowDays}
                  type="button"
                  onClick={() => setDays(windowDays)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    days === windowDays
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {windowDays}d
                </button>
              ))}
            </div>
            <Button size="sm" asChild>
              <Link href="/cloud-accounts">
                <CloudUpload className="h-4 w-4" />
                Import CSV
              </Link>
            </Button>
          </>
        }
      />

      {!me && !authLoading ? (
        <EmptyState
          icon={DollarSign}
          title="Sign in to view live cloud expenditure"
          description="Dashboard KPIs and Recharts visualizations are strictly tenant-isolated and never show fabricated placeholder figures."
          action={
            <Button size="sm" asChild>
              <Link href="/login">Sign In</Link>
            </Button>
          }
        />
      ) : null}

      {me && viewState === "empty" && scope === "demo" ? (
        <Card className="border-warning/30 bg-warning/5">
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <FlaskConical className="h-4 w-4 text-warning" />
              No Synthetic Demo Data Seeded Yet
            </CardTitle>
            <CardDescription>
              Generate 180 days of realistic AWS, Azure, and GCP billing records (plus 4 injected
              anomalies, 9 resource inventory items, and 30 days of CPU telemetry) tagged strictly{" "}
              <code className="font-mono text-xs">is_demo=true</code>.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button size="sm" onClick={handleSeedDemo} disabled={!canSeed || seeding}>
              {seeding ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <FlaskConical className="h-4 w-4" />
              )}
              {seeding ? "Seeding 180-day dataset..." : "Seed 180-Day Demo Dataset"}
            </Button>
          </CardContent>
        </Card>
      ) : null}

      {me && summary?.has_data && scope === "demo" ? (
        <PhaseNoticeBanner
          phase="Synthetic Demo Data"
          message={`Showing ${summary.record_count.toLocaleString()} synthetic billing rows from ${summary.period_start} to ${summary.period_end}. Real imported records remain completely isolated.`}
        />
      ) : null}

      {/* KPI Grid */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label={`Total Spend (${days}d)`}
          value={summary?.has_data ? formatCurrency(summary.total_spend) : "—"}
          hint={
            summary?.has_data
              ? `Daily avg: ${formatCurrency(summary.daily_avg)}`
              : "No records in selected scope"
          }
          icon={DollarSign}
          loading={isLoading}
          status={
            summary?.delta_pct !== null && summary?.delta_pct !== undefined ? (
              <Badge variant={summary.delta_pct > 0 ? "warning" : "success"}>
                {formatPercent(summary.delta_pct, true)}
              </Badge>
            ) : (
              <Badge variant="muted">—</Badge>
            )
          }
        />
        <MetricCard
          label="Budget Utilization"
          value={
            summary?.budget_utilization_pct !== null &&
            summary?.budget_utilization_pct !== undefined
              ? `${summary.budget_utilization_pct.toFixed(1)}%`
              : "—"
          }
          hint={
            summary?.has_data
              ? `MTD spend: ${formatCurrency(summary.mtd_spend)}`
              : "Create a budget in Phase 12"
          }
          icon={Wallet}
          loading={isLoading}
          status={
            <Badge variant="muted">
              {summary?.budget_utilization_pct != null ? "Active" : "No Budgets"}
            </Badge>
          }
        />
        <MetricCard
          label="Est. Monthly Savings"
          value={
            summary?.estimated_monthly_savings !== null &&
            summary?.estimated_monthly_savings !== undefined
              ? formatCurrency(summary.estimated_monthly_savings)
              : "—"
          }
          hint="Read-only verified opportunities"
          icon={Lightbulb}
          loading={isLoading}
          status={<Badge variant="muted">Phase 10</Badge>}
        />
        <MetricCard
          label="Active Anomalies"
          value={summary?.has_data ? String(summary.active_anomalies) : "—"}
          hint="Open spending anomaly alerts"
          icon={Activity}
          loading={isLoading}
          status={
            summary && summary.active_anomalies > 0 ? (
              <Badge variant="destructive">Review</Badge>
            ) : (
              <Badge variant="muted">Phase 8</Badge>
            )
          }
        />
      </section>

      {/* Main Chart + Provider Breakdown */}
      <section className="grid gap-5 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <ChartFrame
            title="Cloud Spending Trend"
            description={`Aggregated ${granularity} expenditure (${days}-day window).`}
            state={viewState}
            onRetry={() => void loadDashboard()}
            actions={
              <Tabs
                value={granularity}
                onValueChange={(v) =>
                  setGranularity(v as "daily" | "weekly" | "monthly")
                }
              >
                <TabsList>
                  <TabsTrigger value="daily">Daily</TabsTrigger>
                  <TabsTrigger value="weekly">Weekly</TabsTrigger>
                  <TabsTrigger value="monthly">Monthly</TabsTrigger>
                </TabsList>
              </Tabs>
            }
          >
            <SpendAreaChart data={trend} />
          </ChartFrame>
        </div>

        <ChartFrame
          title="Provider Breakdown"
          description="AWS, Azure, and GCP share of spend."
          state={viewState}
          onRetry={() => void loadDashboard()}
          emptyTitle="No provider cost records"
        >
          <BreakdownBarChart data={byProvider} layout="horizontal" />
        </ChartFrame>
      </section>

      {/* Service Breakdown */}
      <section className="grid gap-5 lg:grid-cols-2">
        <ChartFrame
          title="Top Services by Cost"
          description="Ranked cloud services driving period expenditure."
          state={viewState}
          onRetry={() => void loadDashboard()}
          emptyTitle="No service breakdown available"
        >
          <BreakdownBarChart data={byService} layout="vertical" />
        </ChartFrame>

        <Card>
          <CardHeader>
            <CardTitle>Top Services Summary</CardTitle>
            <CardDescription>Share of total spend in the active window.</CardDescription>
          </CardHeader>
          <CardContent>
            {byService.length === 0 ? (
              <p className="text-sm text-muted-foreground">No data loaded for this scope.</p>
            ) : (
              <div className="space-y-3">
                {byService.map((svc) => (
                  <div key={svc.name} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium">{svc.name}</span>
                      <span className="tabular-nums text-muted-foreground">
                        {formatCurrency(svc.cost)} ({svc.share_pct}%)
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary">
                      <div
                        className="h-full rounded-full bg-primary"
                        style={{ width: `${Math.min(100, svc.share_pct)}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
