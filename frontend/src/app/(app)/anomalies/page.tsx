"use client";

import * as React from "react";
import Link from "next/link";
import { Activity, CheckCircle2, Info, Loader2, Play, X } from "lucide-react";
import { toast } from "sonner";
import {
  EmptyState,
  PageHeader,
  PhaseNoticeBanner,
} from "@/components/shared/state-views";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/hooks/use-auth";
import { useDatasetScope } from "@/hooks/use-dataset-scope";
import { ApiClientError, apiRequest } from "@/lib/api-client";
import { formatCurrency, formatPercent } from "@/lib/formatters";

interface AnomalyRow {
  id: string;
  detected_date: string;
  provider: string | null;
  service_name: string | null;
  region: string | null;
  actual_cost: number;
  expected_cost: number;
  variance_amount: number;
  variance_pct: number;
  anomaly_score: number;
  severity: "low" | "medium" | "high" | "critical";
  driver_type: string;
  status: "open" | "acknowledged" | "resolved" | "false_positive";
  explanation_json: {
    summary?: string;
    expected_median_usd?: number;
    mad_usd?: number;
    robust_z_score?: number;
    isolation_forest_score?: number;
    ensemble_score?: number;
    usage_change_pct?: number | null;
    unit_rate_change_pct?: number | null;
    method?: string;
  };
}

const SEV_BADGE: Record<AnomalyRow["severity"], "destructive" | "warning" | "default" | "secondary"> = {
  critical: "destructive",
  high: "warning",
  medium: "default",
  low: "secondary",
};

export default function AnomaliesPage() {
  const { scope } = useDatasetScope();
  const { me } = useAuth();
  const [selectedSeverity, setSelectedSeverity] = React.useState("all");
  const [anomalies, setAnomalies] = React.useState<AnomalyRow[]>([]);
  const [selected, setSelected] = React.useState<AnomalyRow | null>(null);
  const [running, setRunning] = React.useState(false);

  const canMutate = me && (me.role === "admin" || me.role === "finance_manager");

  const loadAnomalies = React.useCallback(async () => {
    if (!me) return;
    const sevQ = selectedSeverity !== "all" ? `&severity=${selectedSeverity}` : "";
    try {
      const list = await apiRequest<AnomalyRow[]>(
        `/anomalies?dataset_scope=${scope}${sevQ}`
      );
      setAnomalies(list);
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to load anomalies.");
    }
  }, [me, scope, selectedSeverity]);

  React.useEffect(() => {
    void loadAnomalies();
  }, [loadAnomalies]);

  const handleRunDetection = async () => {
    setRunning(true);
    try {
      const res = await apiRequest<{ message: string }>("/anomalies/detect", {
        method: "POST",
        body: JSON.stringify({ dataset_scope: scope }),
      });
      toast.success("Anomaly scan complete", { description: res.message });
      await loadAnomalies();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Detection run failed.");
    } finally {
      setRunning(false);
    }
  };

  const handleUpdateStatus = async (id: string, status: AnomalyRow["status"]) => {
    try {
      const updated = await apiRequest<AnomalyRow>(`/anomalies/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      toast.success(`Marked as ${status.replace("_", " ")}`);
      setSelected(updated);
      await loadAnomalies();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Status update failed.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Anomaly Detection"
        description="Hybrid trailing-window Robust Z-Score (MAD) + Isolation Forest with quantitative root-cause attribution."
        badge={scope === "demo" ? "Synthetic Demo Scope" : "Live / Imported Scope"}
        actions={
          <Button size="sm" onClick={handleRunDetection} disabled={!canMutate || running}>
            {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
            {running ? "Scanning..." : "Run Detection"}
          </Button>
        }
      />

      <PhaseNoticeBanner
        phase="Explainability Guarantee"
        message="Every anomaly baseline strictly uses prior days (< t). Materiality gates suppress sub-$25 penny noise."
      />

      {/* Severity Filter Pills */}
      <div className="flex flex-wrap items-center gap-2">
        {["all", "critical", "high", "medium", "low"].map((sev) => (
          <button
            key={sev}
            type="button"
            onClick={() => setSelectedSeverity(sev)}
            className={`rounded-full border px-3 py-1 text-xs font-medium capitalize transition-colors ${
              selectedSeverity === sev
                ? "border-primary bg-primary text-primary-foreground"
                : "border-border bg-card text-muted-foreground hover:text-foreground"
            }`}
          >
            {sev === "all" ? "All Severities" : sev}
          </button>
        ))}
      </div>

      {!me ? (
        <EmptyState
          icon={Activity}
          title="Sign in to inspect spending anomalies"
          description="Anomalies and root-cause analyses are strictly tenant-isolated."
          action={
            <Button size="sm" asChild>
              <Link href="/login">Sign In</Link>
            </Button>
          }
        />
      ) : anomalies.length === 0 ? (
        <EmptyState
          icon={Activity}
          title="No anomalies recorded in this view"
          description="Click Run Detection above after importing billing data or seeding the 180-day synthetic demo dataset."
        />
      ) : (
        <div className="grid gap-5 xl:grid-cols-3">
          <div className="xl:col-span-2 overflow-x-auto rounded-xl border border-border bg-card">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-muted/40 text-muted-foreground">
                <tr>
                  <th className="px-4 py-3 font-medium">Date</th>
                  <th className="px-4 py-3 font-medium">Service</th>
                  <th className="px-4 py-3 font-medium">Severity</th>
                  <th className="px-4 py-3 text-right font-medium">Actual</th>
                  <th className="px-4 py-3 text-right font-medium">Variance</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Explain</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {anomalies.map((a) => (
                  <tr
                    key={a.id}
                    className={`cursor-pointer transition-colors hover:bg-muted/30 ${
                      selected?.id === a.id ? "bg-primary/5" : ""
                    }`}
                    onClick={() => setSelected(a)}
                  >
                    <td className="px-4 py-2.5 tabular-nums">{a.detected_date}</td>
                    <td className="px-4 py-2.5">
                      <p className="font-medium">{a.service_name ?? "Org Total"}</p>
                      <p className="text-[11px] text-muted-foreground">
                        {a.provider?.toUpperCase()} · {a.region}
                      </p>
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge variant={SEV_BADGE[a.severity]} className="capitalize">
                        {a.severity}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-right tabular-nums font-medium">
                      {formatCurrency(a.actual_cost)}
                    </td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-warning">
                      +{formatCurrency(a.variance_amount)} ({formatPercent(a.variance_pct, true)})
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge variant="outline" className="capitalize">
                        {a.status.replace("_", " ")}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5">
                      <Button variant="ghost" size="sm" onClick={() => setSelected(a)}>
                        <Info className="h-3.5 w-3.5" />
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Explainability Panel */}
          <Card className="h-fit">
            <CardHeader className="flex flex-row items-start justify-between space-y-0">
              <div>
                <CardTitle className="text-base">Why Was This Flagged?</CardTitle>
                <CardDescription>
                  {selected
                    ? `${selected.service_name} · ${selected.detected_date}`
                    : "Select an anomaly row to inspect quantitative evidence."}
                </CardDescription>
              </div>
              {selected ? (
                <Button variant="ghost" size="icon" onClick={() => setSelected(null)}>
                  <X className="h-4 w-4" />
                </Button>
              ) : null}
            </CardHeader>
            {selected ? (
              <CardContent className="space-y-4 text-xs">
                <p className="leading-relaxed text-muted-foreground">
                  {selected.explanation_json.summary}
                </p>
                <div className="grid grid-cols-2 gap-2.5">
                  {[
                    ["Expected Median", formatCurrency(selected.expected_cost)],
                    ["MAD Dispersion", formatCurrency(selected.explanation_json.mad_usd ?? 0)],
                    ["Robust Z-Score", String(selected.explanation_json.robust_z_score ?? "—")],
                    [
                      "Isolation Forest",
                      String(selected.explanation_json.isolation_forest_score ?? "—"),
                    ],
                    ["Driver Type", selected.driver_type.replace("_", " ")],
                    ["Ensemble Score", String(selected.anomaly_score)],
                  ].map(([k, v]) => (
                    <div key={k} className="rounded-lg border border-border bg-muted/20 p-2.5">
                      <p className="text-[10px] uppercase tracking-wider text-muted-foreground">
                        {k}
                      </p>
                      <p className="mt-0.5 tabular-nums font-semibold capitalize">{v}</p>
                    </div>
                  ))}
                </div>

                {canMutate ? (
                  <div className="flex flex-wrap gap-2 pt-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleUpdateStatus(selected.id, "acknowledged")}
                    >
                      Acknowledge
                    </Button>
                    <Button
                      size="sm"
                      onClick={() => handleUpdateStatus(selected.id, "resolved")}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Resolve
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleUpdateStatus(selected.id, "false_positive")}
                    >
                      False Positive
                    </Button>
                  </div>
                ) : null}
              </CardContent>
            ) : (
              <CardContent className="text-xs text-muted-foreground">
                Click any detected anomaly to view its MAD Z-score, Isolation Forest score, and
                root-cause driver classification.
              </CardContent>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
