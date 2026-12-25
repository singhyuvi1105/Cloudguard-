export type DatasetScope = "real" | "demo";

export type UserRole = "admin" | "finance_manager" | "viewer";

export type ViewState = "ready" | "loading" | "empty" | "error";

export interface NavItem {
  label: string;
  href: string;
  icon: string;
  group: "Overview" | "FinOps Intelligence" | "Governance" | "Workspace";
  badge?: string;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
    request_id?: string;
  };
}
