"use client";

import * as React from "react";
import Link from "next/link";
import {
  Cloud,
  FileSpreadsheet,
  FlaskConical,
  Loader2,
  ShieldCheck,
  Trash2,
  Upload,
} from "lucide-react";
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
import { ApiClientError, apiRequest } from "@/lib/api-client";

interface ImportJob {
  id: string;
  source_type: string;
  file_name: string | null;
  status: string;
  total_rows: number;
  inserted_rows: number;
  skipped_duplicates: number;
  error_rows: number;
  error_summary_json: { row: number; error: string }[];
  created_at: string;
}

const PROVIDERS = [
  {
    name: "Amazon Web Services (AWS)",
    short: "AWS",
    status: "Primary Integration · Phase 11",
    badgeVariant: "default" as const,
    auth: "STS AssumeRole + External ID (RO Key fallback)",
    capabilities: [
      "Cost Explorer (ce:GetCostAndUsage)",
      "EC2 / EBS Inventory Describe-Only",
      "CloudWatch Read-Only Telemetry",
    ],
  },
  {
    name: "Microsoft Azure",
    short: "Azure",
    status: "Adapter Ready · Planned",
    badgeVariant: "muted" as const,
    auth: "Service Principal (Cost Management Reader)",
    capabilities: [
      "Normalized FOCUS schema compatible",
      "CSV billing import supported now",
      "Live API adapter stubbed cleanly",
    ],
  },
  {
    name: "Google Cloud Platform (GCP)",
    short: "GCP",
    status: "Adapter Ready · Planned",
    badgeVariant: "muted" as const,
    auth: "Service Account (BigQuery Billing Viewer)",
    capabilities: [
      "Normalized FOCUS schema compatible",
      "CSV billing import supported now",
      "Live API adapter stubbed cleanly",
    ],
  },
];

export default function CloudAccountsPage() {
  const { me } = useAuth();
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);
  const [selectedFile, setSelectedFile] = React.useState<File | null>(null);
  const [uploading, setUploading] = React.useState(false);
  const [seeding, setSeeding] = React.useState(false);
  const [jobs, setJobs] = React.useState<ImportJob[]>([]);

  const canWrite = me && (me.role === "admin" || me.role === "finance_manager");
  const isAdmin = me?.role === "admin";

  const loadJobs = React.useCallback(async () => {
    if (!me) return;
    try {
      const list = await apiRequest<ImportJob[]>("/imports");
      setJobs(list);
    } catch {
      // Quietly handle when backend is unreachable
    }
  }, [me]);

  React.useEffect(() => {
    void loadJobs();
  }, [loadJobs]);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".csv")) {
      toast.error("Please select a UTF-8 .csv billing export.");
      return;
    }
    setSelectedFile(file);
  };

  const handleUploadCsv = async () => {
    if (!selectedFile) return;
    setUploading(true);
    try {
      const form = new FormData();
      form.append("file", selectedFile);
      const job = await apiRequest<ImportJob>("/imports/csv", {
        method: "POST",
        body: form,
      });
      toast.success(`CSV import ${job.status}`, {
        description: `Inserted ${job.inserted_rows}, skipped ${job.skipped_duplicates} duplicates, ${job.error_rows} errors.`,
      });
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      await loadJobs();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "CSV upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleSeedDemo = async () => {
    setSeeding(true);
    try {
      const res = await apiRequest<{ message: string }>("/demo/seed", { method: "POST" });
      toast.success("Demo dataset ready", { description: res.message });
      await loadJobs();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Demo seeding failed.");
    } finally {
      setSeeding(false);
    }
  };

  const handleResetDemo = async () => {
    try {
      const res = await apiRequest<{ message: string }>("/demo/reset", { method: "DELETE" });
      toast.success("Demo data reset", { description: res.message });
      await loadJobs();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Demo reset failed.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cloud Accounts & Ingestion"
        description="Connect read-only cloud providers, import real billing CSVs, or manage the isolated synthetic demo dataset."
        badge="Read-Only IAM"
      />

      <PhaseNoticeBanner
        phase="Zero Write Permissions"
        readOnly
        message="CLOUDGUARD uses infra/aws/cloudguard-readonly-policy.json. CSV imports are tagged data_source='csv_import' (is_demo=false) and never mixed with synthetic demo rows."
      />

      {/* Provider Adapter Cards */}
      <section className="grid gap-5 lg:grid-cols-3">
        {PROVIDERS.map((provider) => (
          <Card key={provider.short} className="flex flex-col">
            <CardHeader>
              <div className="flex items-start justify-between gap-2">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/10 text-primary">
                  <Cloud className="h-5 w-5" />
                </div>
                <Badge variant={provider.badgeVariant}>{provider.status}</Badge>
              </div>
              <CardTitle className="pt-2">{provider.name}</CardTitle>
              <CardDescription>{provider.auth}</CardDescription>
            </CardHeader>
            <CardContent className="flex-1 space-y-2">
              {provider.capabilities.map((cap) => (
                <div
                  key={cap}
                  className="flex items-center gap-2 text-xs text-muted-foreground"
                >
                  <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-success" />
                  <span>{cap}</span>
                </div>
              ))}
            </CardContent>
            <CardFooter className="border-t border-border/60 pt-4">
              <Button
                variant={provider.short === "AWS" ? "default" : "outline"}
                size="sm"
                className="w-full"
                onClick={() =>
                  toast.info(`${provider.short} connector`, {
                    description:
                      provider.short === "AWS"
                        ? "AWS STS AssumeRole verification activates in Phase 11."
                        : "Architecture interface is ready; live adapter is planned post-MVP.",
                  })
                }
              >
                {provider.short === "AWS" ? "Configure Read-Only AWS" : "View Adapter Spec"}
              </Button>
            </CardFooter>
          </Card>
        ))}
      </section>

      {/* CSV Upload + Demo Dataset Controls */}
      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileSpreadsheet className="h-4 w-4 text-primary" />
              Billing CSV Upload (Real Scope)
            </CardTitle>
            <CardDescription>
              Supports canonical or AWS CUR-aliased headers with SHA-256 duplicate skipping. Test
              with{" "}
              <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs">
                sample_data/cloudguard_demo_aws_cur.csv
              </code>
              .
            </CardDescription>
          </CardHeader>
          <CardContent>
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={handleFileChange}
            />
            <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-muted/20 px-6 py-8 text-center">
              <div className="flex h-11 w-11 items-center justify-center rounded-full bg-primary/10 text-primary">
                <Upload className="h-5 w-5" />
              </div>
              <p className="mt-3 text-sm font-medium">
                {selectedFile
                  ? `${selectedFile.name} (${(selectedFile.size / 1024).toFixed(1)} KB)`
                  : "Select a billing CSV file to import"}
              </p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={!canWrite}
                >
                  Choose CSV
                </Button>
                {selectedFile ? (
                  <Button size="sm" onClick={handleUploadCsv} disabled={uploading}>
                    {uploading ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Upload className="h-4 w-4" />
                    )}
                    {uploading ? "Importing..." : "Upload & Import"}
                  </Button>
                ) : null}
              </div>
              {!me ? (
                <p className="mt-3 text-xs text-muted-foreground">
                  <Link href="/login" className="text-primary underline">
                    Sign in
                  </Link>{" "}
                  as Admin or Finance Manager to upload billing data.
                </p>
              ) : null}
            </div>
          </CardContent>
        </Card>

        <Card className="border-warning/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <FlaskConical className="h-4 w-4 text-warning" />
              Synthetic Demo Dataset
            </CardTitle>
            <CardDescription>
              Isolated 180-day multi-cloud dataset with 4 anomalies & telemetry metrics (
              <code className="font-mono text-xs">is_demo=true</code>).
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            <Button
              size="sm"
              className="w-full"
              onClick={handleSeedDemo}
              disabled={!canWrite || seeding}
            >
              {seeding ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <FlaskConical className="h-4 w-4" />
              )}
              Seed 180-Day Demo Data
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="w-full"
              onClick={handleResetDemo}
              disabled={!isAdmin}
            >
              <Trash2 className="h-4 w-4" />
              Reset Demo Data Only
            </Button>
          </CardContent>
        </Card>
      </div>

      {/* Import History */}
      {jobs.length === 0 ? (
        <EmptyState
          icon={Cloud}
          title="No import jobs yet"
          description="Upload a billing CSV or seed the synthetic demo dataset to see ingestion counts and validation logs."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-border bg-card">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-muted/40 text-muted-foreground">
              <tr>
                <th className="px-4 py-3 font-medium">Source</th>
                <th className="px-4 py-3 font-medium">File</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Inserted</th>
                <th className="px-4 py-3 font-medium">Duplicates</th>
                <th className="px-4 py-3 font-medium">Errors</th>
                <th className="px-4 py-3 font-medium">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {jobs.map((job) => (
                <tr key={job.id}>
                  <td className="px-4 py-2.5">
                    <Badge variant={job.source_type === "synthetic_demo" ? "warning" : "secondary"}>
                      {job.source_type}
                    </Badge>
                  </td>
                  <td className="px-4 py-2.5 font-mono">{job.file_name ?? "—"}</td>
                  <td className="px-4 py-2.5">
                    <Badge
                      variant={
                        job.status === "completed"
                          ? "success"
                          : job.status === "failed"
                          ? "destructive"
                          : "warning"
                      }
                    >
                      {job.status}
                    </Badge>
                  </td>
                  <td className="px-4 py-2.5 tabular-nums">{job.inserted_rows}</td>
                  <td className="px-4 py-2.5 tabular-nums">{job.skipped_duplicates}</td>
                  <td className="px-4 py-2.5 tabular-nums">{job.error_rows}</td>
                  <td className="px-4 py-2.5 tabular-nums text-muted-foreground">
                    {new Date(job.created_at).toLocaleString()}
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
