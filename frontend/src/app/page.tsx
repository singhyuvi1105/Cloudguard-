import Link from "next/link";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Cloud,
  Database,
  FileText,
  Lightbulb,
  Lock,
  ShieldCheck,
  TrendingUp,
  Wallet,
} from "lucide-react";
import { BrandLogo } from "@/components/shared/brand-logo";
import { ThemeToggle } from "@/components/shared/theme-toggle";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const CORE_MODULES = [
  {
    icon: BarChart3,
    title: "Cost Analytics",
    desc: "Service, region, provider, account, team, and project breakdowns with explicit Unallocated tracking.",
  },
  {
    icon: Activity,
    title: "AI Anomaly Detection",
    desc: "Hybrid Seasonal MAD + Isolation Forest with materiality gates and structured root-cause attribution.",
  },
  {
    icon: TrendingUp,
    title: "ML Cost Forecasting",
    desc: "7, 30, and 90-day walk-forward predictions benchmarked against Seasonal Naive with 80/95% intervals.",
  },
  {
    icon: Lightbulb,
    title: "Optimization Engine",
    desc: "Evidence-tiered recommendations (metric_verified vs. billing_only) with transparent savings math.",
  },
  {
    icon: Wallet,
    title: "Budgets & Alerts",
    desc: "Monthly spending limits with deduplicated 50%, 75%, 90%, and 100% threshold notifications.",
  },
  {
    icon: FileText,
    title: "Executive Reports",
    desc: "ReportLab-generated PDF summaries and formula-escaped CSV exports for finance stakeholders.",
  },
  {
    icon: Cloud,
    title: "Multi-Cloud Ready",
    desc: "AWS read-only adapter first (STS AssumeRole + External ID) with clean Azure and GCP interfaces.",
  },
  {
    icon: Lock,
    title: "Multi-Tenant RBAC",
    desc: "Admin, Finance Manager, and Viewer roles backed by PostgreSQL Row-Level Security.",
  },
];

const INTEGRITY_PILLARS = [
  {
    icon: ShieldCheck,
    title: "Never Modifies Your Cloud",
    body: "Strictly read-only IAM policy. CLOUDGUARD recommends optimizations—humans approve and execute every change.",
  },
  {
    icon: Database,
    title: "Real vs. Demo Isolation",
    body: "Every row carries data_source and is_demo tags. Synthetic data is clearly labeled and never mixed with real bills.",
  },
  {
    icon: TrendingUp,
    title: "Zero-Leakage Evaluation",
    body: "Chronological splits only, real MAE/RMSE/sMAPE/WAPE metrics, and honest reporting if ML doesn't beat baseline.",
  },
];

const TECH_STACK = [
  "Next.js",
  "TypeScript",
  "Tailwind CSS",
  "Recharts",
  "FastAPI",
  "Pydantic v2",
  "PostgreSQL 16 + RLS",
  "Redis + Celery",
  "Scikit-learn",
  "ReportLab",
  "Docker",
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-background">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-border/80 bg-background/85 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <BrandLogo href="/" />
          <nav className="hidden items-center gap-6 text-sm text-muted-foreground md:flex">
            <a href="#modules" className="hover:text-foreground">
              Modules
            </a>
            <a href="#principles" className="hover:text-foreground">
              Principles
            </a>
            <a href="#architecture" className="hover:text-foreground">
              Stack
            </a>
          </nav>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <Button variant="ghost" size="sm" asChild>
              <Link href="/login">Log in</Link>
            </Button>
            <Button size="sm" asChild>
              <Link href="/signup">
                Get Started
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden border-b border-border/70">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,hsl(var(--primary)/0.12),transparent_65%)]" />
        <div className="relative mx-auto max-w-5xl px-4 py-20 text-center sm:px-6 sm:py-28 lg:px-8">
          <Badge variant="default" className="mb-5 px-3 py-1">
            B.Tech Final-Year Major Project · Enterprise FinOps Platform
          </Badge>
          <h1 className="text-4xl font-bold tracking-tight sm:text-5xl lg:text-6xl">
            Intelligent Cloud Cost Control{" "}
            <span className="text-primary">Without Guesswork</span>
          </h1>
          <p className="mx-auto mt-6 max-w-2xl text-base text-muted-foreground sm:text-lg">
            CLOUDGUARD unifies multi-cloud billing analytics, explainable anomaly
            detection, leakage-free ML forecasting, and read-only optimization
            recommendations inside a secure multi-tenant workspace.
          </p>
          <div className="mt-9 flex flex-wrap items-center justify-center gap-3">
            <Button size="lg" asChild>
              <Link href="/dashboard">
                Explore UI Workspace
                <ArrowRight className="h-4 w-4" />
              </Link>
            </Button>
            <Button variant="outline" size="lg" asChild>
              <Link href="/signup">Create Organization</Link>
            </Button>
          </div>
          <p className="mt-5 text-xs text-muted-foreground">
            Current milestone: <strong>Phase 3 (UI/UX & Frontend Setup)</strong> ·
            Backend API, Auth, and ML engines activate sequentially in Phases 4–12.
          </p>
        </div>
      </section>

      {/* Integrity Pillars */}
      <section id="principles" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="grid gap-5 md:grid-cols-3">
          {INTEGRITY_PILLARS.map((pillar) => {
            const Icon = pillar.icon;
            return (
              <Card key={pillar.title} className="bg-card/80">
                <CardHeader>
                  <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-lg bg-primary/10 text-primary">
                    <Icon className="h-5 w-5" />
                  </div>
                  <CardTitle>{pillar.title}</CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-sm leading-relaxed text-muted-foreground">
                    {pillar.body}
                  </p>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </section>

      {/* Modules Grid */}
      <section
        id="modules"
        className="border-y border-border/70 bg-muted/25 py-16"
      >
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl">
            <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
              Platform Capabilities
            </h2>
            <p className="mt-2 text-sm text-muted-foreground">
              Ten cohesive modules designed with production FinOps workflows and
              strict auditability.
            </p>
          </div>

          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {CORE_MODULES.map((mod) => {
              const Icon = mod.icon;
              return (
                <Card key={mod.title} className="transition-colors hover:border-primary/40">
                  <CardContent className="p-5">
                    <Icon className="h-5 w-5 text-primary" />
                    <h3 className="mt-3 text-sm font-semibold">{mod.title}</h3>
                    <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                      {mod.desc}
                    </p>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </div>
      </section>

      {/* Tech Stack Strip */}
      <section
        id="architecture"
        className="mx-auto max-w-7xl px-4 py-16 text-center sm:px-6 lg:px-8"
      >
        <h2 className="text-lg font-semibold">Modern Enterprise Stack</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Built to run cleanly locally on Windows and deploy on free-tier cloud services.
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-2">
          {TECH_STACK.map((item) => (
            <Badge key={item} variant="secondary" className="px-3 py-1 text-xs">
              {item}
            </Badge>
          ))}
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-border py-8">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-4 px-4 text-xs text-muted-foreground sm:flex-row sm:px-6 lg:px-8">
          <BrandLogo href="/" />
          <p>
            CLOUDGUARD FinOps Platform · Read-Only · Multi-Tenant · Explainable AI
          </p>
        </div>
      </footer>
    </div>
  );
}
