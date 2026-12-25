"use client";

import * as React from "react";
import Link from "next/link";
import { Bell, CheckCheck } from "lucide-react";
import { toast } from "sonner";
import { EmptyState, PageHeader } from "@/components/shared/state-views";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useAuth } from "@/hooks/use-auth";
import { ApiClientError, apiRequest } from "@/lib/api-client";

interface NotifRow {
  id: string;
  type: string;
  severity: "info" | "warning" | "high" | "critical";
  title: string;
  body: string;
  link_path: string | null;
  is_read: boolean;
  created_at: string;
}

const SEV_MAP = {
  critical: "destructive",
  high: "warning",
  warning: "warning",
  info: "secondary",
} as const;

export default function NotificationsPage() {
  const { me } = useAuth();
  const [filter, setFilter] = React.useState<"all" | "unread">("all");
  const [items, setItems] = React.useState<NotifRow[]>([]);

  const loadItems = React.useCallback(async () => {
    if (!me) return;
    try {
      const list = await apiRequest<NotifRow[]>(
        `/notifications?unread_only=${filter === "unread"}`
      );
      setItems(list);
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to load notifications.");
    }
  }, [me, filter]);

  React.useEffect(() => {
    void loadItems();
  }, [loadItems]);

  const handleMarkRead = async (id: string) => {
    try {
      await apiRequest<NotifRow>(`/notifications/${id}/read`, { method: "PATCH" });
      await loadItems();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to mark read.");
    }
  };

  const handleReadAll = async () => {
    try {
      const res = await apiRequest<{ marked_read: number }>("/notifications/read-all", {
        method: "POST",
      });
      toast.success(`Marked ${res.marked_read} notification(s) as read.`);
      await loadItems();
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Failed to update.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Notifications"
        description="In-app inbox for budget threshold alerts, anomalies, and forecast completion."
        actions={
          me ? (
            <Button variant="outline" size="sm" onClick={handleReadAll}>
              <CheckCheck className="h-4 w-4" />
              Mark All Read
            </Button>
          ) : null
        }
      />

      <div className="flex items-center gap-2">
        {(["all", "unread"] as const).map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setFilter(tab)}
            className={`rounded-full border px-3 py-1 text-xs font-medium capitalize transition-colors ${
              filter === tab
                ? "border-primary bg-primary text-primary-foreground"
                : "border-border bg-card text-muted-foreground hover:text-foreground"
            }`}
          >
            {tab === "all" ? "All Notifications" : "Unread Only"}
          </button>
        ))}
      </div>

      {!me ? (
        <EmptyState
          icon={Bell}
          title="Sign in to view notifications"
          description="Alerts are strictly tenant-isolated."
          action={
            <Button size="sm" asChild>
              <Link href="/login">Sign In</Link>
            </Button>
          }
        />
      ) : items.length === 0 ? (
        <EmptyState
          icon={Bell}
          title={filter === "unread" ? "No unread notifications" : "Notification inbox is empty"}
          description="Run anomaly detection, train forecasts, or create a budget to generate alerts."
        />
      ) : (
        <div className="space-y-3">
          {items.map((n) => (
            <Card key={n.id} className={n.is_read ? "opacity-70" : "border-primary/30"}>
              <CardContent className="flex flex-wrap items-start justify-between gap-3 p-4">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={SEV_MAP[n.severity]}>{n.severity}</Badge>
                    <span className="text-[11px] uppercase text-muted-foreground">{n.type}</span>
                    <span className="text-[11px] text-muted-foreground">
                      {new Date(n.created_at).toLocaleString()}
                    </span>
                  </div>
                  <h3 className="text-sm font-semibold">{n.title}</h3>
                  <p className="text-xs text-muted-foreground">{n.body}</p>
                </div>
                <div className="flex items-center gap-2">
                  {n.link_path ? (
                    <Button variant="outline" size="sm" asChild>
                      <Link href={n.link_path}>View</Link>
                    </Button>
                  ) : null}
                  {!n.is_read ? (
                    <Button variant="ghost" size="sm" onClick={() => handleMarkRead(n.id)}>
                      Mark Read
                    </Button>
                  ) : null}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
