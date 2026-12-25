"use client";

import * as React from "react";
import Link from "next/link";
import { CheckCircle2, Lightbulb, Loader2, Play, ShieldCheck, X } from "lucide-react";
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
import { formatCurrency } from "@/lib/formatters";

interface RecRow {
  id: string;
  category: string;
  provider: string;
  service_name: string;
  region: string;
  resource_id: string | null;
  title: string;
  summary: string;
  evidence_level: "metric_verified" | "billing_only";
  estimated_monthly_savings: number;
  confidence_score: number;
  explanation_json: {
    formula?: string;
    assumptions?: string[];
    limitations?: string[];
  };
  manual_steps_json: string[];
  status: "open" | "in_review" | "accepted" | "dismissed" | "implemented_manual";
  is_read_only: boolean;
}

interface SavingsSummary {
  identified_monthly_savings: number;
  accepted_monthly_savings: number;
  realized_monthly_savings: number;
  open_count: number;
  accepted_count: number;
  realized_count: number;
}

export default function RecommendationsPage() {
  const { scope } = useDatasetScope();
  const { me } = useAuth();
  const [evidenceFilter, setEvidenceFilter] = React.useState<"all" | "metric_verified" | "billing_only">("all");
  const [recs, setRecs] = React.useState<RecRow[]>([]);
  const [summary, setSummary] = React.useState<SavingsSummary | null>(null);
  const [selected, setSelected] = React.useState<RecRow | null>(null);
  const [running, setRunning] = React.useState(false);

  const canMutate = me && (me.role === "admin" || me.role === "finance_manager");

  const loadData = React.useCallback(async () => {
    if (!me) return;
    const evQ = evidenceFilter !== "all" ? `&evidence_level=${evidenceFilter}` : "";
    try {
      const [list, sum] = await Promise.all([
        apiRequest<RecRow[]>(`/recommendations?dataset_scope=${scope}${evQ}`),
        apiRequest<SavingsSummary>(`/savings/summary?dataset_scope=${scope}`),
      ]);
      setRecs(list);
      setSummary(sum);
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to load recommendations.");
    }
  }, [me, scope, evidenceFilter]);

  React.useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleAnalyze = async () => {
    setRunning(true);
    try {
      const res = await apiRequest<{ message: string }>("/recommendations/analyze", {
        method: "POST",
        body: JSON.stringify({ dataset_scope: scope }),
      });
      toast.success("Optimization scan complete", { description: res.message });
      await loadData();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Analysis failed.");
    } finally {
      setRunning(false);
    }
  };

  const handleStatus = async (id: string, status: RecRow["status"]) => {
    try {
      const updated = await apiRequest<RecRow>(`/recommendations/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      toast.success(`Updated to ${status.replace("_", " ")}`);
      setSelected(updated);
      await loadData();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Update failed.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Optimization Recommendations"
        description="Evidence-tiered right-sizing, unattached storage, storage tier, and commitment opportunities."
        badge="Read-Only Advisor"
        actions={
          <Button size="sm" onClick={handleAnalyze} disabled={!canMutate || running}>
            {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
            {running ? "Analyzing..." : "Analyze Spend"}
          </Button>
        }
      />

      <PhaseNoticeBanner
        phase="Evidence Integrity Rule"
        readOnly
        message="CLOUDGUARD never claims a resource is 'idle' solely from billing data. Recommendations without CloudWatch/inventory telemetry are badged billing_only, and zero automated writes are ever executed."
      />

      {/* Savings Funnel */}
      <div className="grid gap-4 md:grid-cols-3">
        {[
          {
            stage: "Identified Savings",
            desc: `${summary?.open_count ?? 0} open / in-review items`,
            value: summary ? formatCurrency(summary.identified_monthly_savings) : "—",
          },
          {
            stage: "Accepted Savings",
            desc: `${summary?.accepted_count ?? 0} approved for manual action`,
            value: summary ? formatCurrency(summary.accepted_monthly_savings) : "—",
          },
          {
            stage: "Realized Savings",
            desc: `${summary?.realized_count ?? 0} logged in savings_ledger`,
            value: summary ? formatCurrency(summary.realized_monthly_savings) : "—",
          },
        ].map((item) => (
          <Card key={item.stage}>
            <CardHeader className="pb-2">
              <CardDescription>{item.stage}</CardDescription>
              <CardTitle className="tabular-nums text-2xl">{item.value}</CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">{item.desc}</CardContent>
          </Card>
        ))}
      </div>

      {/* Evidence Filter */}
      <div className="flex flex-wrap items-center gap-2">
        {[
          { id: "all" as const, label: "All Evidence Levels" },
          { id: "metric_verified" as const, label: "Metric Verified" },
          { id: "billing_only" as const, label: "Billing Only" },
        ].map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setEvidenceFilter(tab.id)}
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
              evidenceFilter === tab.id
                ? "border-primary bg-primary text-primary-foreground"
                : "border-border bg-card text-muted-foreground hover:text-foreground"
            }`}
          >
            {tab.id === "metric_verified" ? <ShieldCheck className="h-3.5 w-3.5" /> : null}
            {tab.label}
          </button>
        ))}
      </div>

      {!me ? (
        <EmptyState
          icon={Lightbulb}
          title="Sign in to view optimization recommendations"
          description="Savings analysis and ledger tracking are strictly tenant-isolated."
          action={
            <Button size="sm" asChild>
              <Link href="/login">Sign In</Link>
            </Button>
          }
        />
      ) : recs.length === 0 ? (
        <EmptyState
          icon={Lightbulb}
          title="No recommendations generated yet"
          description="Click Analyze Spend above after importing billing data or seeding the synthetic demo dataset."
        />
      ) : (
        <div className="grid gap-5 xl:grid-cols-3">
          <div className="xl:col-span-2 space-y-3">
            {recs.map((rec) => (
              <Card
                key={rec.id}
                onClick={() => setSelected(rec)}
                className={`cursor-pointer transition-colors hover:border-primary/40 ${
                  selected?.id === rec.id ? "border-primary bg-primary/5" : ""
                }`}
              >
                <CardContent className="p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge
                          variant={rec.evidence_level === "metric_verified" ? "success" : "warning"}
                        >
                          {rec.evidence_level}
                        </Badge>
                        <Badge variant="outline" className="capitalize">
                          {rec.status.replace("_", " ")}
                        </Badge>
                        <span className="text-[11px] uppercase text-muted-foreground">
                          {rec.provider} · {rec.region}
                        </span>
                      </div>
                      <h3 className="text-sm font-semibold">{rec.title}</h3>
                      <p className="text-xs text-muted-foreground">{rec.summary}</p>
                    </div>
                    <div className="text-right">
                      <p className="tabular-nums text-lg font-semibold text-success">
                        {formatCurrency(rec.estimated_monthly_savings)}
                      </p>
                      <p className="text-[10px] uppercase text-muted-foreground">est / month</p>
                    </div>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>

          {/* Transparent Explanation Panel */}
          <Card className="h-fit">
            <CardHeader className="flex flex-row items-start justify-between space-y-0">
              <div>
                <CardTitle className="text-base">Formula & Manual Steps</CardTitle>
                <CardDescription>
                  {selected ? selected.category.replace("_", " ") : "Select a recommendation."}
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
                <div className="rounded-lg border border-border bg-muted/30 p-3 font-mono">
                  {selected.explanation_json.formula ?? "—"}
                </div>
                {selected.manual_steps_json.length > 0 ? (
                  <div className="space-y-1.5">
                    <p className="font-semibold text-foreground">Manual Action Steps (Read-Only)</p>
                    <ol className="list-decimal space-y-1 pl-4 text-muted-foreground">
                      {selected.manual_steps_json.map((step) => (
                        <li key={step}>{step}</li>
                      ))}
                    </ol>
                  </div>
                ) : null}
                {canMutate ? (
                  <div className="flex flex-wrap gap-2 pt-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleStatus(selected.id, "accepted")}
                    >
                      Accept
                    </Button>
                    <Button
                      size="sm"
                      onClick={() => handleStatus(selected.id, "implemented_manual")}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Mark Realized
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleStatus(selected.id, "dismissed")}
                    >
                      Dismiss
                    </Button>
                  </div>
                ) : null}
              </CardContent>
            ) : (
              <CardContent className="text-xs text-muted-foreground">
                Inspect savings calculation formulas, assumptions, limitations, and manual
                execution steps here.
              </CardContent>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
