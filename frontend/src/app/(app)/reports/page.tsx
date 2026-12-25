"use client";

import * as React from "react";
import Link from "next/link";
import { Download, FileDown, FileSpreadsheet, FileText, Loader2, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import {
  EmptyState,
  PageHeader,
  PhaseNoticeBanner,
} from "@/components/shared/state-views";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useAuth } from "@/hooks/use-auth";
import { useDatasetScope } from "@/hooks/use-dataset-scope";
import { API_BASE_URL, ApiClientError, apiRequest, getAccessToken } from "@/lib/api-client";

interface ReportRow {
  id: string;
  report_type: string;
  format: "pdf" | "csv";
  period_start: string;
  period_end: string;
  dataset_scope: string;
  file_size_bytes: number | null;
  status: string;
  created_at: string;
}

const REPORT_TYPES = [
  {
    type: "monthly_summary",
    format: "pdf" as const,
    title: "Monthly Spending Summary",
    label: "PDF (ReportLab)",
    desc: "Executive summary of spend totals, top services, and provider share.",
    icon: FileText,
  },
  {
    type: "savings_report",
    format: "pdf" as const,
    title: "Savings & Optimization Report",
    label: "PDF (ReportLab)",
    desc: "Recommendations with evidence levels, workflow status, and savings estimates.",
    icon: ShieldCheck,
  },
  {
    type: "anomaly_digest",
    format: "pdf" as const,
    title: "Anomaly Digest",
    label: "PDF (ReportLab)",
    desc: "Chronological table of detected spikes, severities, and variances.",
    icon: FileText,
  },
  {
    type: "cost_export_csv",
    format: "csv" as const,
    title: "Filtered Cost Ledger Export",
    label: "CSV (Sanitized)",
    desc: "Formula-injection-safe CSV export preserving data_source attribution.",
    icon: FileSpreadsheet,
  },
];

export default function ReportsPage() {
  const { scope } = useDatasetScope();
  const { me } = useAuth();
  const [reports, setReports] = React.useState<ReportRow[]>([]);
  const [busyType, setBusyType] = React.useState<string | null>(null);

  const canGenerate = me && (me.role === "admin" || me.role === "finance_manager");

  const loadReports = React.useCallback(async () => {
    if (!me) return;
    try {
      const list = await apiRequest<ReportRow[]>("/reports");
      setReports(list);
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to load reports.");
    }
  }, [me]);

  React.useEffect(() => {
    void loadReports();
  }, [loadReports]);

  const handleGenerate = async (reportType: string, format: "pdf" | "csv") => {
    setBusyType(reportType);
    try {
      await apiRequest<ReportRow>("/reports", {
        method: "POST",
        body: JSON.stringify({ report_type: reportType, format, dataset_scope: scope }),
      });
      toast.success("Report generated and ready to download.");
      await loadReports();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Generation failed.");
    } finally {
      setBusyType(null);
    }
  };

  const handleDownload = async (r: ReportRow) => {
    try {
      const token = getAccessToken();
      const res = await fetch(`${API_BASE_URL}/reports/${r.id}/download`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        credentials: "include",
      });
      if (!res.ok) throw new Error("Download failed");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `cloudguard-${r.report_type}-${r.period_end}.${r.format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error("Unable to download report artifact.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports & Exports"
        description="Generate executive ReportLab PDF reports and formula-sanitized CSV exports."
        badge={scope === "demo" ? "Synthetic Demo Scope" : "Live / Imported Scope"}
      />

      <PhaseNoticeBanner
        phase="Security & Format Integrity"
        readOnly
        message="PDFs render via pure-Python ReportLab (zero external URL fetching / SSRF). CSV exports neutralize leading =, +, -, and @ formula characters."
      />

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {REPORT_TYPES.map((rep) => {
          const Icon = rep.icon;
          return (
            <Card key={rep.type} className="flex flex-col">
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary/10 text-primary">
                    <Icon className="h-4 w-4" />
                  </div>
                  <Badge variant="outline">{rep.label}</Badge>
                </div>
                <CardTitle className="pt-2 text-sm">{rep.title}</CardTitle>
                <CardDescription className="text-xs leading-relaxed">{rep.desc}</CardDescription>
              </CardHeader>
              <CardContent className="flex-1" />
              <CardFooter className="border-t border-border/60 pt-3">
                <Button
                  size="sm"
                  variant="outline"
                  className="w-full"
                  disabled={!canGenerate || busyType === rep.type}
                  onClick={() => handleGenerate(rep.type, rep.format)}
                >
                  {busyType === rep.type ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <FileDown className="h-3.5 w-3.5" />
                  )}
                  Generate
                </Button>
              </CardFooter>
            </Card>
          );
        })}
      </section>

      {!me ? (
        <EmptyState
          icon={FileText}
          title="Sign in to generate or download reports"
          description="Reports are strictly scoped per organization."
          action={
            <Button size="sm" asChild>
              <Link href="/login">Sign In</Link>
            </Button>
          }
        />
      ) : reports.length === 0 ? (
        <EmptyState
          icon={FileText}
          title="No reports generated yet"
          description="Choose a report card above to produce a PDF or sanitized CSV."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-border bg-card">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-muted/40 text-muted-foreground">
              <tr>
                <th className="px-4 py-3 font-medium">Report</th>
                <th className="px-4 py-3 font-medium">Scope</th>
                <th className="px-4 py-3 font-medium">Period</th>
                <th className="px-4 py-3 font-medium">Size</th>
                <th className="px-4 py-3 text-right font-medium">Download</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {reports.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-2.5 font-medium">
                    {r.report_type.replace(/_/g, " ")}{" "}
                    <Badge variant="outline" className="ml-1 uppercase">
                      {r.format}
                    </Badge>
                  </td>
                  <td className="px-4 py-2.5">
                    <Badge variant={r.dataset_scope === "demo" ? "warning" : "secondary"}>
                      {r.dataset_scope}
                    </Badge>
                  </td>
                  <td className="px-4 py-2.5 tabular-nums text-muted-foreground">
                    {r.period_start} → {r.period_end}
                  </td>
                  <td className="px-4 py-2.5 tabular-nums text-muted-foreground">
                    {r.file_size_bytes ? `${(r.file_size_bytes / 1024).toFixed(1)} KB` : "—"}
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <Button size="sm" variant="ghost" onClick={() => handleDownload(r)}>
                      <Download className="h-3.5 w-3.5" />
                      Download
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
