import Link from "next/link";
import { ShieldCheck } from "lucide-react";
import { BrandLogo } from "@/components/shared/brand-logo";
import { ThemeToggle } from "@/components/shared/theme-toggle";

export default function AuthLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      {/* Left Enterprise Brand Panel */}
      <div className="relative hidden flex-col justify-between border-r border-border bg-card p-10 lg:flex">
        <div className="flex items-center justify-between">
          <BrandLogo href="/" />
          <ThemeToggle />
        </div>

        <div className="max-w-md space-y-6">
          <div className="inline-flex items-center gap-2 rounded-full border border-primary/25 bg-primary/10 px-3 py-1 text-xs font-medium text-primary">
            <ShieldCheck className="h-3.5 w-3.5" />
            Read-Only Enterprise FinOps
          </div>
          <h1 className="text-3xl font-semibold tracking-tight leading-tight">
            Honest cloud cost intelligence built on real telemetry and
            leak-free ML.
          </h1>
          <ul className="space-y-3 text-sm text-muted-foreground">
            <li className="flex gap-2.5">
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-primary" />
              Tenant-isolated architecture with PostgreSQL Row-Level Security.
            </li>
            <li className="flex gap-2.5">
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-primary" />
              Hybrid anomaly detection with quantitative root-cause attribution.
            </li>
            <li className="flex gap-2.5">
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-primary" />
              Strict separation between synthetic demo data and real billing
              records.
            </li>
          </ul>
        </div>

        <p className="text-xs text-muted-foreground">
          © {new Date().getFullYear()} CLOUDGUARD · B.Tech Final-Year Major
          Project ·{" "}
          <Link href="/" className="underline underline-offset-4 hover:text-foreground">
            Back to overview
          </Link>
        </p>
      </div>

      {/* Right Auth Form Column */}
      <div className="flex flex-col">
        <div className="flex items-center justify-between p-4 lg:hidden">
          <BrandLogo href="/" />
          <ThemeToggle />
        </div>
        <main className="flex flex-1 items-center justify-center p-6 sm:p-10">
          <div className="w-full max-w-md">{children}</div>
        </main>
      </div>
    </div>
  );
}
