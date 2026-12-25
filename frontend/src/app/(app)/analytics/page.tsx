"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowDownRight, ArrowUpRight, Layers, TrendingUp } from "lucide-react";
import { toast } from "sonner";
import { BreakdownBarChart, type BreakdownDatum } from "@/components/charts/breakdown-bar-chart";
import { ChartFrame } from "@/components/charts/chart-frame";
import { SpendAreaChart, type SpendPoint } from "@/components/charts/spend-area-chart";
import {
  EmptyState,
  PageHeader,
  PhaseNoticeBanner,
} from "@/components/shared/state-views";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAuth } from "@/hooks/use-auth";
import { useDatasetScope } from "@/hooks/use-dataset-scope";
import { ApiClientError, apiRequest } from "@/lib/api-client";
import { formatCurrency, formatPercent } from "@/lib/formatters";
import type { ViewState } from "@/types";

interface Mover {
  name: string;
  current_spend: number;
  prior_spend: number;
  delta_amount: number;
  delta_pct: number | null;
}

interface AllocationData {
  total_spend: number;
  unallocated_spend: number;
  unallocated_pct: number;
  by_team: (BreakdownDatum & { is_unallocated: boolean })[];
  by_project: (BreakdownDatum & { is_unallocated: boolean })[];
}

interface MultiCloudData {
  provider_totals: Record<string, number>;
  categories: { category: string; aws: number; azure: number; gcp: number; total: number }[];
}

interface LedgerRow {
  id: string;
  usage_date: string;
  provider: string;
  service_name: string;
  region: string;
  billed_cost: number;
  team_name: string | null;
  project_name: string | null;
  data_source: string;
}

export default function AnalyticsPage() {
  const { scope } = useDatasetScope();
  const { me, isLoading: authLoading } = useAuth();
  const [days, setDays] = React.useState<30 | 90 | 180>(30);
  const [providerFilter, setProviderFilter] = React.useState<string>("");
  const [viewState, setViewState] = React.useState<ViewState>("empty");
  const [trend, setTrend] = React.useState<SpendPoint[]>([]);
  const [byService, setByService] = React.useState<BreakdownDatum[]>([]);
  const [byRegion, setByRegion] = React.useState<BreakdownDatum[]>([]);
  const [risers, setRisers] = React.useState<Mover[]>([]);
  const [fallers, setFallers] = React.useState<Mover[]>([]);
  const [allocation, setAllocation] = React.useState<AllocationData | null>(null);
  const [multiCloud, setMultiCloud] = React.useState<MultiCloudData | null>(null);
  const [ledger, setLedger] = React.useState<LedgerRow[]>([]);
  const [ledgerTotal, setLedgerTotal] = React.useState(0);
  const [offset, setOffset] = React.useState(0);
  const limit = 15;

  const loadAnalytics = React.useCallback(async () => {
    if (!me) {
      setViewState("empty");
      return;
    }
    setViewState("loading");
    const provQ = providerFilter ? `&provider=${providerFilter}` : "";
    try {
      const [ts, svc, reg, mv, alloc, mc, rec] = await Promise.all([
        apiRequest<{ points: { period: string; cost: number }[]; total_spend: number }>(
          `/analytics/timeseries?dataset_scope=${scope}&days=${days}${provQ}`
        ),
        apiRequest<{ items: BreakdownDatum[] }>(
          `/analytics/breakdown?dataset_scope=${scope}&dimension=service&days=${days}${provQ}`
        ),
        apiRequest<{ items: BreakdownDatum[] }>(
          `/analytics/breakdown?dataset_scope=${scope}&dimension=region&days=${days}${provQ}`
        ),
        apiRequest<{ risers: Mover[]; fallers: Mover[] }>(
          `/analytics/movers?dataset_scope=${scope}&days=${days}`
        ),
        apiRequest<AllocationData>(
          `/analytics/allocation?dataset_scope=${scope}&days=${days}`
        ),
        apiRequest<MultiCloudData>(
          `/analytics/multi-cloud?dataset_scope=${scope}&days=${days}`
        ),
        apiRequest<{ total_rows: number; items: LedgerRow[] }>(
          `/analytics/records?dataset_scope=${scope}&days=${days}${provQ}&limit=${limit}&offset=${offset}`
        ),
      ]);
      setTrend(ts.points.map((p) => ({ date: p.period.slice(5), cost: p.cost })));
      setByService(svc.items);
      setByRegion(reg.items);
      setRisers(mv.risers);
      setFallers(mv.fallers);
      setAllocation(alloc);
      setMultiCloud(mc);
      setLedger(rec.items);
      setLedgerTotal(rec.total_rows);
      setViewState(ts.points.length > 0 ? "ready" : "empty");
    } catch (err) {
      setViewState("error");
      toast.error(err instanceof ApiClientError ? err.message : "Failed to load analytics.");
    }
  }, [me, scope, days, providerFilter, offset]);

  React.useEffect(() => {
    if (!authLoading) {
      void loadAnalytics();
    }
  }, [authLoading, loadAnalytics]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cost Analytics"
        description="Historical spending trends, service/region breakdowns, team & project allocation, and multi-cloud comparison."
        badge={scope === "demo" ? "Synthetic Demo Scope" : "Live / Imported Scope"}
        actions={
          <>
            <div className="flex items-center gap-1 rounded-lg border border-border bg-card p-1">
              {[
                { label: "All", val: "" },
                { label: "AWS", val: "aws" },
                { label: "Azure", val: "azure" },
                { label: "GCP", val: "gcp" },
              ].map((p) => (
                <button
                  key={p.label}
                  type="button"
                  onClick={() => {
                    setOffset(0);
                    setProviderFilter(p.val);
                  }}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    providerFilter === p.val
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-1 rounded-lg border border-border bg-card p-1">
              {([30, 90, 180] as const).map((w) => (
                <button
                  key={w}
                  type="button"
                  onClick={() => {
                    setOffset(0);
                    setDays(w);
                  }}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    days === w
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {w}d
                </button>
              ))}
            </div>
          </>
        }
      />

      <PhaseNoticeBanner
        phase="Transparent Allocation"
        message="Untagged or shared infrastructure spend is always surfaced explicitly as Unallocated—never hidden or arbitrarily redistributed."
      />

      {!me && !authLoading ? (
        <EmptyState
          icon={TrendingUp}
          title="Sign in to explore cost analytics"
          description="Breakdowns, allocation rules, and ledger exports are strictly tenant-isolated."
          action={
            <Button size="sm" asChild>
              <Link href="/login">Sign In</Link>
            </Button>
          }
        />
      ) : (
        <Tabs defaultValue="service">
          <TabsList className="flex h-auto flex-wrap justify-start gap-1">
            <TabsTrigger value="service">Services & Movers</TabsTrigger>
            <TabsTrigger value="region">Regions</TabsTrigger>
            <TabsTrigger value="allocation">Team & Project</TabsTrigger>
            <TabsTrigger value="multicloud">Multi-Cloud Compare</TabsTrigger>
            <TabsTrigger value="ledger">Cost Ledger ({ledgerTotal})</TabsTrigger>
          </TabsList>

          <TabsContent value="service" className="space-y-5">
            <div className="grid gap-5 lg:grid-cols-2">
              <ChartFrame
                title="Filtered Spend Trend"
                description={`${days}-day daily cost trajectory.`}
                state={viewState}
                onRetry={() => void loadAnalytics()}
              >
                <SpendAreaChart data={trend} />
              </ChartFrame>
              <ChartFrame
                title="Service-Wise Breakdown"
                description="Ranked by total billed cost."
                state={viewState}
                onRetry={() => void loadAnalytics()}
              >
                <BreakdownBarChart data={byService.slice(0, 8)} layout="vertical" />
              </ChartFrame>
            </div>

            <div className="grid gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <ArrowUpRight className="h-4 w-4 text-warning" />
                    Top Risers (Period-over-Period)
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  {risers.length === 0 ? (
                    <p className="text-xs text-muted-foreground">No rising services in window.</p>
                  ) : (
                    <div className="space-y-2.5">
                      {risers.map((m) => (
                        <div
                          key={m.name}
                          className="flex items-center justify-between rounded-lg border border-border px-3 py-2 text-xs"
                        >
                          <span className="font-medium">{m.name}</span>
                          <span className="tabular-nums text-warning">
                            +{formatCurrency(m.delta_amount)}
                            {m.delta_pct != null ? ` (${formatPercent(m.delta_pct, true)})` : ""}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <ArrowDownRight className="h-4 w-4 text-success" />
                    Top Fallers (Period-over-Period)
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  {fallers.length === 0 ? (
                    <p className="text-xs text-muted-foreground">No falling services in window.</p>
                  ) : (
                    <div className="space-y-2.5">
                      {fallers.map((m) => (
                        <div
                          key={m.name}
                          className="flex items-center justify-between rounded-lg border border-border px-3 py-2 text-xs"
                        >
                          <span className="font-medium">{m.name}</span>
                          <span className="tabular-nums text-success">
                            {formatCurrency(m.delta_amount)}
                            {m.delta_pct != null ? ` (${formatPercent(m.delta_pct, true)})` : ""}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>
          </TabsContent>

          <TabsContent value="region">
            <ChartFrame
              title="Region-Wise Cost Distribution"
              description="Spend aggregated by cloud region."
              state={viewState}
              onRetry={() => void loadAnalytics()}
            >
              <BreakdownBarChart data={byRegion} layout="vertical" />
            </ChartFrame>
          </TabsContent>

          <TabsContent value="allocation" className="space-y-5">
            {allocation && allocation.unallocated_spend > 0 ? (
              <Card className="border-warning/30 bg-warning/5">
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm">Explicit Unallocated Spend</CardTitle>
                  <CardDescription>
                    <strong className="text-foreground">
                      {formatCurrency(allocation.unallocated_spend)} ({allocation.unallocated_pct}%)
                    </strong>{" "}
                    of spend has no team/project tag assigned yet.
                  </CardDescription>
                </CardHeader>
              </Card>
            ) : null}

            <div className="grid gap-5 lg:grid-cols-2">
              <ChartFrame
                title="Team Allocation"
                description="Cost-center ownership breakdown."
                state={viewState}
                onRetry={() => void loadAnalytics()}
              >
                <BreakdownBarChart data={allocation?.by_team ?? []} layout="vertical" />
              </ChartFrame>
              <ChartFrame
                title="Project Allocation"
                description="Workload-level ownership breakdown."
                state={viewState}
                onRetry={() => void loadAnalytics()}
              >
                <BreakdownBarChart data={allocation?.by_project ?? []} layout="vertical" />
              </ChartFrame>
            </div>
          </TabsContent>

          <TabsContent value="multicloud" className="space-y-5">
            {multiCloud ? (
              <div className="overflow-x-auto rounded-xl border border-border bg-card">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-muted/40 text-muted-foreground">
                    <tr>
                      <th className="px-4 py-3 font-medium">Category</th>
                      <th className="px-4 py-3 font-medium">AWS</th>
                      <th className="px-4 py-3 font-medium">Azure</th>
                      <th className="px-4 py-3 font-medium">GCP</th>
                      <th className="px-4 py-3 font-medium">Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {multiCloud.categories.map((row) => (
                      <tr key={row.category}>
                        <td className="px-4 py-2.5 font-medium capitalize">{row.category}</td>
                        <td className="px-4 py-2.5 tabular-nums">{formatCurrency(row.aws)}</td>
                        <td className="px-4 py-2.5 tabular-nums">{formatCurrency(row.azure)}</td>
                        <td className="px-4 py-2.5 tabular-nums">{formatCurrency(row.gcp)}</td>
                        <td className="px-4 py-2.5 tabular-nums font-semibold">
                          {formatCurrency(row.total)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState
                icon={Layers}
                title="No multi-cloud records"
                description="Import billing CSVs or seed the demo dataset to compare AWS, Azure, and GCP."
              />
            )}
          </TabsContent>

          <TabsContent value="ledger" className="space-y-4">
            {ledger.length === 0 ? (
              <EmptyState
                icon={Layers}
                title="No cost ledger rows"
                description="Upload a billing CSV or seed the synthetic demo dataset."
              />
            ) : (
              <>
                <div className="overflow-x-auto rounded-xl border border-border bg-card">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-border bg-muted/40 text-muted-foreground">
                      <tr>
                        <th className="px-4 py-3 font-medium">Date</th>
                        <th className="px-4 py-3 font-medium">Provider</th>
                        <th className="px-4 py-3 font-medium">Service</th>
                        <th className="px-4 py-3 font-medium">Region</th>
                        <th className="px-4 py-3 font-medium">Team / Project</th>
                        <th className="px-4 py-3 font-medium">Source</th>
                        <th className="px-4 py-3 text-right font-medium">Billed Cost</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {ledger.map((row) => (
                        <tr key={row.id}>
                          <td className="px-4 py-2.5 tabular-nums">{row.usage_date}</td>
                          <td className="px-4 py-2.5 uppercase">{row.provider}</td>
                          <td className="px-4 py-2.5 font-medium">{row.service_name}</td>
                          <td className="px-4 py-2.5 text-muted-foreground">{row.region}</td>
                          <td className="px-4 py-2.5 text-muted-foreground">
                            {row.team_name ?? "Unallocated"} / {row.project_name ?? "Unallocated"}
                          </td>
                          <td className="px-4 py-2.5">
                            <Badge variant={row.data_source === "synthetic_demo" ? "warning" : "secondary"}>
                              {row.data_source}
                            </Badge>
                          </td>
                          <td className="px-4 py-2.5 text-right tabular-nums font-medium">
                            {formatCurrency(row.billed_cost)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="flex items-center justify-between text-xs text-muted-foreground">
                  <span>
                    Showing {offset + 1}–{Math.min(offset + limit, ledgerTotal)} of {ledgerTotal}
                  </span>
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={offset === 0}
                      onClick={() => setOffset(Math.max(0, offset - limit))}
                    >
                      Previous
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={offset + limit >= ledgerTotal}
                      onClick={() => setOffset(offset + limit)}
                    >
                      Next
                    </Button>
                  </div>
                </div>
              </>
            )}
          </TabsContent>
        </Tabs>
      )}
    </div>
  );
}
