"use client";

import * as React from "react";
import Link from "next/link";
import { BrainCircuit, Loader2, SlidersHorizontal, Trash2, TrendingUp } from "lucide-react";
import { toast } from "sonner";
import { ChartFrame } from "@/components/charts/chart-frame";
import { ForecastChart, type ForecastSeriesDatum } from "@/components/charts/forecast-chart";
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
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAuth } from "@/hooks/use-auth";
import { useDatasetScope } from "@/hooks/use-dataset-scope";
import { ApiClientError, apiRequest } from "@/lib/api-client";
import { formatCurrency } from "@/lib/formatters";
import type { ViewState } from "@/types";

interface ModelRun {
  id: string;
  algorithm: string;
  horizon_days: number | null;
  train_start: string;
  train_end: string;
  test_start: string;
  test_end: string;
  mae: number | null;
  rmse: number | null;
  smape: number | null;
  wape: number | null;
  baseline_wape: number | null;
  beats_baseline: boolean | null;
  coverage_80_pct: number | null;
  is_active: boolean;
  status: string;
}

interface SimResult {
  id: string | null;
  name: string;
  baseline_monthly_cost: number;
  projected_monthly_cost: number;
  monthly_delta: number;
  annualized_delta: number;
  breakdown: Record<string, unknown>;
}

export default function ForecastingPage() {
  const { scope } = useDatasetScope();
  const { me } = useAuth();
  const [horizon, setHorizon] = React.useState<"7" | "30" | "90">("30");
  const [viewState, setViewState] = React.useState<ViewState>("empty");
  const [series, setSeries] = React.useState<ForecastSeriesDatum[]>([]);
  const [projectedTotal, setProjectedTotal] = React.useState(0);
  const [activeModel, setActiveModel] = React.useState<ModelRun | null>(null);
  const [models, setModels] = React.useState<ModelRun[]>([]);
  const [training, setTraining] = React.useState(false);

  // What-If simulator state
  const [simName, setSimName] = React.useState("FinOps Target Scenario");
  const [growthPct, setGrowthPct] = React.useState("5");
  const [spShiftPct, setSpShiftPct] = React.useState("40");
  const [rsPct, setRsPct] = React.useState("10");
  const [stPct, setStPct] = React.useState("50");
  const [simResult, setSimResult] = React.useState<SimResult | null>(null);
  const [savedSims, setSavedSims] = React.useState<SimResult[]>([]);

  const canTrain = me && (me.role === "admin" || me.role === "finance_manager");

  const loadForecasts = React.useCallback(async () => {
    if (!me) {
      setViewState("empty");
      return;
    }
    setViewState("loading");
    try {
      const [fc, mList, sims] = await Promise.all([
        apiRequest<{
          active_model: ModelRun | null;
          series: ForecastSeriesDatum[];
          projected_total: number;
        }>(`/forecasts?dataset_scope=${scope}&horizon_days=${horizon}`),
        apiRequest<ModelRun[]>(
          `/forecasts/models?dataset_scope=${scope}&horizon_days=${horizon}`
        ),
        apiRequest<SimResult[]>("/simulations"),
      ]);
      setSeries(fc.series);
      setProjectedTotal(fc.projected_total);
      setActiveModel(fc.active_model);
      setModels(mList);
      setSavedSims(sims);
      setViewState(fc.series.length > 0 ? "ready" : "empty");
    } catch (err) {
      setViewState("error");
      toast.error(err instanceof ApiClientError ? err.message : "Failed to load forecasts.");
    }
  }, [me, scope, horizon]);

  React.useEffect(() => {
    void loadForecasts();
  }, [loadForecasts]);

  const handleTrain = async () => {
    setTraining(true);
    try {
      const res = await apiRequest<{ status: string; message: string }>("/forecasts/train", {
        method: "POST",
        body: JSON.stringify({ dataset_scope: scope, horizon_days: Number(horizon) }),
      });
      if (res.status === "completed") {
        toast.success("Model training complete", { description: res.message });
      } else {
        toast.warning("Insufficient history", { description: res.message });
      }
      await loadForecasts();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Training failed.");
    } finally {
      setTraining(false);
    }
  };

  const handleSimulate = async (save: boolean) => {
    try {
      const res = await apiRequest<SimResult>("/simulations/run", {
        method: "POST",
        body: JSON.stringify({
          name: simName.trim() || "Scenario",
          dataset_scope: scope,
          monthly_growth_pct: Number(growthPct),
          savings_plan_shift_pct: Number(spShiftPct),
          rightsizing_savings_pct: Number(rsPct),
          storage_tier_shift_pct: Number(stPct),
          save_scenario: save,
        }),
      });
      setSimResult(res);
      if (save) {
        toast.success("Scenario saved.");
        await loadForecasts();
      }
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Simulation failed.");
    }
  };

  const handleDeleteSim = async (id: string) => {
    try {
      await apiRequest<{ status: string }>(`/simulations/${id}`, { method: "DELETE" });
      toast.success("Scenario deleted.");
      await loadForecasts();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Delete failed.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Forecasting & What-If Simulator"
        description="7, 30, and 90-day predictions with empirical 80%/95% intervals and chronological baseline evaluation."
        badge={scope === "demo" ? "Synthetic Demo Scope" : "Live / Imported Scope"}
        actions={
          <Button size="sm" onClick={handleTrain} disabled={!canTrain || training}>
            {training ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <BrainCircuit className="h-4 w-4" />
            )}
            {training ? "Training..." : `Train ${horizon}d Forecast`}
          </Button>
        }
      />

      <PhaseNoticeBanner
        phase="Zero Data Leakage Policy"
        message="Chronological holdout split only (train_end < test_start). Compares Ridge and HistGradientBoostingRegressor against Seasonal Naive; reports honestly if ML does not beat baseline."
      />

      {!me ? (
        <EmptyState
          icon={TrendingUp}
          title="Sign in to run forecasts & simulations"
          description="Model runs, evaluation metrics, and saved scenarios are strictly tenant-isolated."
          action={
            <Button size="sm" asChild>
              <Link href="/login">Sign In</Link>
            </Button>
          }
        />
      ) : (
        <>
          <ChartFrame
            title={`Actual vs. Predicted Cost (${horizon}-Day Horizon)`}
            description={
              activeModel
                ? `Active model: ${activeModel.algorithm} · Projected ${horizon}d total: ${formatCurrency(projectedTotal)}`
                : "Solid line = actual spend · Dashed = forecast · Shaded = empirical 80%/95% bands."
            }
            state={viewState}
            onRetry={() => void loadForecasts()}
            actions={
              <Tabs value={horizon} onValueChange={(v) => setHorizon(v as "7" | "30" | "90")}>
                <TabsList>
                  <TabsTrigger value="7">7-Day</TabsTrigger>
                  <TabsTrigger value="30">30-Day</TabsTrigger>
                  <TabsTrigger value="90">90-Day</TabsTrigger>
                </TabsList>
              </Tabs>
            }
          >
            <ForecastChart data={series} />
          </ChartFrame>

          <div className="grid gap-5 xl:grid-cols-2">
            {/* Model Evaluation Comparison */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <TrendingUp className="h-4 w-4 text-primary" />
                  ML Model Evaluation ({horizon}d)
                </CardTitle>
                <CardDescription>
                  Logged in <code className="font-mono text-xs">ml_model_runs</code> (lower WAPE wins).
                </CardDescription>
              </CardHeader>
              <CardContent>
                {models.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    Click &quot;Train {horizon}d Forecast&quot; to evaluate Seasonal Naive, Ridge, and
                    HistGradientBoostingRegressor.
                  </p>
                ) : (
                  <div className="overflow-x-auto rounded-lg border border-border">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-muted/50 text-muted-foreground">
                        <tr>
                          <th className="px-3 py-2 font-medium">Algorithm</th>
                          <th className="px-3 py-2 font-medium">MAE</th>
                          <th className="px-3 py-2 font-medium">RMSE</th>
                          <th className="px-3 py-2 font-medium">WAPE</th>
                          <th className="px-3 py-2 font-medium">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {models.slice(0, 6).map((m) => (
                          <tr key={m.id}>
                            <td className="px-3 py-2 font-medium">{m.algorithm}</td>
                            <td className="px-3 py-2 tabular-nums">
                              {m.mae != null ? formatCurrency(m.mae) : "—"}
                            </td>
                            <td className="px-3 py-2 tabular-nums">
                              {m.rmse != null ? formatCurrency(m.rmse) : "—"}
                            </td>
                            <td className="px-3 py-2 tabular-nums">
                              {m.wape != null ? `${m.wape.toFixed(1)}%` : "—"}
                            </td>
                            <td className="px-3 py-2">
                              {m.is_active ? (
                                <Badge variant="success">Active Winner</Badge>
                              ) : m.beats_baseline ? (
                                <Badge variant="default">Beats Naive</Badge>
                              ) : (
                                <Badge variant="muted">{m.status}</Badge>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* What-If Simulator */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <SlidersHorizontal className="h-4 w-4 text-primary" />
                  What-If Cost Simulation
                </CardTitle>
                <CardDescription>
                  Deterministic delta against trailing 30-day category spend.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-1.5">
                  <Label htmlFor="simName">Scenario Name</Label>
                  <Input
                    id="simName"
                    value={simName}
                    onChange={(e) => setSimName(e.target.value)}
                  />
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <Label htmlFor="growth">Monthly Growth (%)</Label>
                    <Input
                      id="growth"
                      type="number"
                      value={growthPct}
                      onChange={(e) => setGrowthPct(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sp">Savings Plan Shift (%)</Label>
                    <Input
                      id="sp"
                      type="number"
                      value={spShiftPct}
                      onChange={(e) => setSpShiftPct(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="rs">Compute Right-Sizing (%)</Label>
                    <Input
                      id="rs"
                      type="number"
                      value={rsPct}
                      onChange={(e) => setRsPct(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="st">Storage Tier Shift (%)</Label>
                    <Input
                      id="st"
                      type="number"
                      value={stPct}
                      onChange={(e) => setStPct(e.target.value)}
                    />
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" onClick={() => handleSimulate(false)}>
                    Calculate Delta
                  </Button>
                  <Button size="sm" onClick={() => handleSimulate(true)}>
                    Save Scenario
                  </Button>
                </div>

                {simResult ? (
                  <div className="rounded-lg border border-primary/25 bg-primary/5 p-3 text-xs space-y-1">
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Baseline Monthly</span>
                      <span className="tabular-nums font-medium">
                        {formatCurrency(simResult.baseline_monthly_cost)}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Projected Monthly</span>
                      <span className="tabular-nums font-semibold">
                        {formatCurrency(simResult.projected_monthly_cost)}
                      </span>
                    </div>
                    <div className="flex justify-between border-t border-border pt-1">
                      <span className="font-medium">Annualized Delta</span>
                      <span
                        className={`tabular-nums font-semibold ${
                          simResult.annualized_delta <= 0 ? "text-success" : "text-warning"
                        }`}
                      >
                        {simResult.annualized_delta > 0 ? "+" : ""}
                        {formatCurrency(simResult.annualized_delta)}/yr
                      </span>
                    </div>
                  </div>
                ) : null}
              </CardContent>
            </Card>
          </div>

          {savedSims.length > 0 ? (
            <div className="overflow-x-auto rounded-xl border border-border bg-card">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border bg-muted/40 text-muted-foreground">
                  <tr>
                    <th className="px-4 py-3 font-medium">Saved Scenario</th>
                    <th className="px-4 py-3 text-right font-medium">Baseline / mo</th>
                    <th className="px-4 py-3 text-right font-medium">Projected / mo</th>
                    <th className="px-4 py-3 text-right font-medium">Annual Delta</th>
                    <th className="px-4 py-3 text-right font-medium">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {savedSims.map((s) => (
                    <tr key={s.id}>
                      <td className="px-4 py-2.5 font-medium">{s.name}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">
                        {formatCurrency(s.baseline_monthly_cost)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums">
                        {formatCurrency(s.projected_monthly_cost)}
                      </td>
                      <td
                        className={`px-4 py-2.5 text-right tabular-nums font-semibold ${
                          s.annualized_delta <= 0 ? "text-success" : "text-warning"
                        }`}
                      >
                        {formatCurrency(s.annualized_delta)}/yr
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        {canTrain && s.id ? (
                          <Button
                            variant="ghost"
                            size="icon"
                            onClick={() => handleDeleteSim(s.id as string)}
                          >
                            <Trash2 className="h-3.5 w-3.5 text-muted-foreground" />
                          </Button>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}
