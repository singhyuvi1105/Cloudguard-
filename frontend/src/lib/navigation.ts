import {
  Activity,
  BarChart3,
  Bell,
  Cloud,
  FileText,
  LayoutDashboard,
  Lightbulb,
  Settings,
  TrendingUp,
  UserCircle2,
  Wallet,
  type LucideIcon,
} from "lucide-react";

export interface SidebarNavItem {
  label: string;
  href: string;
  icon: LucideIcon;
  section: "Overview" | "FinOps & AI" | "Governance" | "Account";
  phase?: string;
}

export const SIDEBAR_NAV_ITEMS: SidebarNavItem[] = [
  { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard, section: "Overview" },
  { label: "Cloud Accounts", href: "/cloud-accounts", icon: Cloud, section: "Overview" },
  { label: "Cost Analytics", href: "/analytics", icon: BarChart3, section: "FinOps & AI" },
  { label: "Anomaly Detection", href: "/anomalies", icon: Activity, section: "FinOps & AI" },
  { label: "Forecasting", href: "/forecasting", icon: TrendingUp, section: "FinOps & AI" },
  { label: "Recommendations", href: "/recommendations", icon: Lightbulb, section: "FinOps & AI" },
  { label: "Budgets", href: "/budgets", icon: Wallet, section: "Governance" },
  { label: "Reports", href: "/reports", icon: FileText, section: "Governance" },
  { label: "Notifications", href: "/notifications", icon: Bell, section: "Governance" },
  { label: "Settings", href: "/settings", icon: Settings, section: "Account" },
  { label: "Profile", href: "/profile", icon: UserCircle2, section: "Account" },
];

export const NAV_SECTIONS: SidebarNavItem["section"][] = [
  "Overview",
  "FinOps & AI",
  "Governance",
  "Account",
];
