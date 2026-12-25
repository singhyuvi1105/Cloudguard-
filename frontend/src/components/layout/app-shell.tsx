"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Bell,
  Database,
  FlaskConical,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { BrandLogo } from "@/components/shared/brand-logo";
import { ThemeToggle } from "@/components/shared/theme-toggle";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { useAuth } from "@/hooks/use-auth";
import { useDatasetScope } from "@/hooks/use-dataset-scope";
import { NAV_SECTIONS, SIDEBAR_NAV_ITEMS } from "@/lib/navigation";
import { cn } from "@/lib/utils";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [collapsed, setCollapsed] = React.useState(false);
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const { scope, toggleScope } = useDatasetScope();
  const { me, logout } = useAuth();

  const initials = me
    ? me.user.full_name
        .split(" ")
        .map((p) => p[0])
        .join("")
        .slice(0, 2)
        .toUpperCase()
    : "CG";

  const handleLogout = async () => {
    await logout();
    toast.success("Signed out cleanly.");
    router.push("/login");
  };

  React.useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  const renderNavLinks = (isCollapsed: boolean) => (
    <nav aria-label="Primary navigation" className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
      {NAV_SECTIONS.map((section) => {
        const items = SIDEBAR_NAV_ITEMS.filter((item) => item.section === section);
        return (
          <div key={section} className="space-y-1">
            {!isCollapsed ? (
              <p className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-widest text-muted-foreground/80">
                {section}
              </p>
            ) : null}
            {items.map((item) => {
              const Icon = item.icon;
              const isActive =
                pathname === item.href ||
                (item.href !== "/dashboard" && pathname.startsWith(item.href));
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  title={isCollapsed ? item.label : undefined}
                  className={cn(
                    "group flex items-center gap-3 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-sidebar-accent text-sidebar-accent-foreground"
                      : "text-sidebar-foreground hover:bg-accent hover:text-accent-foreground",
                    isCollapsed && "justify-center px-2"
                  )}
                >
                  <Icon
                    className={cn(
                      "h-4 w-4 shrink-0",
                      isActive
                        ? "text-primary"
                        : "text-muted-foreground group-hover:text-foreground"
                    )}
                  />
                  {!isCollapsed ? <span className="truncate">{item.label}</span> : null}
                </Link>
              );
            })}
          </div>
        );
      })}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-background">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "sticky top-0 hidden h-screen shrink-0 flex-col border-r border-sidebar-border bg-sidebar transition-[width] duration-200 lg:flex",
          collapsed ? "w-[72px]" : "w-[252px]"
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-sidebar-border px-4">
          <BrandLogo href="/dashboard" compact={collapsed} />
          <Button
            variant="ghost"
            size="icon"
            className={cn("h-7 w-7 text-muted-foreground", collapsed && "hidden")}
            aria-label="Collapse sidebar"
            onClick={() => setCollapsed(true)}
          >
            <PanelLeftClose className="h-4 w-4" />
          </Button>
        </div>

        {renderNavLinks(collapsed)}

        <Separator />
        <div className="p-3">
          {collapsed ? (
            <Button
              variant="ghost"
              size="icon"
              className="w-full"
              aria-label="Expand sidebar"
              onClick={() => setCollapsed(false)}
            >
              <PanelLeftOpen className="h-4 w-4" />
            </Button>
          ) : (
            <div className="rounded-lg border border-border bg-muted/40 p-3 text-xs">
              <div className="flex items-center gap-2 font-medium text-foreground">
                <ShieldCheck className="h-3.5 w-3.5 text-success" />
                Read-Only Posture
              </div>
              <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground">
                Zero automated write or delete actions on cloud infrastructure.
              </p>
            </div>
          )}
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-background/80 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex h-full w-[268px] flex-col border-r border-sidebar-border bg-sidebar shadow-xl">
            <div className="flex h-16 items-center justify-between border-b border-sidebar-border px-4">
              <BrandLogo href="/dashboard" />
              <Button
                variant="ghost"
                size="icon"
                aria-label="Close navigation menu"
                onClick={() => setMobileOpen(false)}
              >
                <X className="h-4 w-4" />
              </Button>
            </div>
            {renderNavLinks(false)}
          </aside>
        </div>
      ) : null}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-border bg-background/90 px-4 backdrop-blur md:px-6">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="icon"
              className="lg:hidden"
              aria-label="Open navigation menu"
              onClick={() => setMobileOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </Button>

            {/* Dataset Scope Switcher */}
            <button
              type="button"
              onClick={toggleScope}
              className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3 py-1.5 text-xs font-medium transition-colors hover:border-primary/40"
              aria-label="Toggle dataset scope between demo and real"
            >
              {scope === "demo" ? (
                <>
                  <FlaskConical className="h-3.5 w-3.5 text-warning" />
                  <span className="hidden sm:inline">Scope:</span>
                  <span className="font-semibold text-warning">
                    Demo Dataset
                  </span>
                </>
              ) : (
                <>
                  <Database className="h-3.5 w-3.5 text-success" />
                  <span className="hidden sm:inline">Scope:</span>
                  <span className="font-semibold text-success">
                    Live / Imported
                  </span>
                </>
              )}
            </button>
          </div>

          <div className="flex items-center gap-2">
            {me ? (
              <Badge variant="secondary" className="hidden md:inline-flex capitalize">
                {me.organization.name} · {me.role.replace("_", " ")}
              </Badge>
            ) : (
              <Button variant="outline" size="sm" className="hidden sm:inline-flex" asChild>
                <Link href="/login">Sign in</Link>
              </Button>
            )}
            <Button variant="ghost" size="icon" asChild>
              <Link href="/notifications" aria-label="Notifications">
                <Bell className="h-4 w-4" />
              </Link>
            </Button>
            <ThemeToggle />
            <Link
              href="/profile"
              className="flex h-8 w-8 items-center justify-center rounded-full border border-border bg-primary/10 text-xs font-semibold text-primary transition-colors hover:bg-primary/20"
              aria-label="Profile"
              title={me ? `${me.user.full_name} (${me.user.email})` : "Profile & Preferences"}
            >
              {initials}
            </Link>
            {me ? (
              <Button
                variant="ghost"
                size="icon"
                aria-label="Sign out"
                title="Sign out"
                onClick={handleLogout}
              >
                <LogOut className="h-4 w-4" />
              </Button>
            ) : null}
          </div>
        </header>

        {/* Persistent Demo Isolation Banner */}
        {scope === "demo" ? (
          <div className="border-b border-warning/25 bg-warning/10 px-4 py-2 text-xs text-foreground md:px-6">
            <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-2">
              <span className="flex items-center gap-2">
                <FlaskConical className="h-3.5 w-3.5 shrink-0 text-warning" />
                <span>
                  <strong>Demo Scope Active:</strong> Real and synthetic billing
                  records are strictly separated. No synthetic rows are shown
                  until the Phase 6 seeder runs.
                </span>
              </span>
              <button
                type="button"
                onClick={toggleScope}
                className="font-semibold text-primary underline-offset-4 hover:underline"
              >
                Switch to Live / Imported
              </button>
            </div>
          </div>
        ) : null}

        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 md:px-6 md:py-8">
          <div className="animate-fade-in">{children}</div>
        </main>
      </div>
    </div>
  );
}
