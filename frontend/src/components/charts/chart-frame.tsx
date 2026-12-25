"use client";

import * as React from "react";
import { BarChart3 } from "lucide-react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/shared/state-views";
import type { ViewState } from "@/types";

export function ChartFrame({
  title,
  description,
  actions,
  state = "empty",
  emptyTitle = "Awaiting billing data",
  emptyDescription = "Connect a read-only AWS account, import a billing CSV, or generate the isolated synthetic demo dataset once the backend API is enabled in Phase 6.",
  onRetry,
  children,
}: {
  title: string;
  description: string;
  actions?: React.ReactNode;
  state?: ViewState;
  emptyTitle?: string;
  emptyDescription?: string;
  onRetry?: () => void;
  children?: React.ReactNode;
}) {
  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <CardTitle>{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </div>
        {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
      </CardHeader>
      <CardContent>
        {state === "loading" ? (
          <div className="space-y-3 py-2">
            <Skeleton className="h-[220px] w-full rounded-lg" />
            <div className="flex justify-between">
              <Skeleton className="h-3 w-16" />
              <Skeleton className="h-3 w-16" />
              <Skeleton className="h-3 w-16" />
              <Skeleton className="h-3 w-16" />
            </div>
          </div>
        ) : state === "error" ? (
          <ErrorState onRetry={onRetry} />
        ) : state === "empty" ? (
          <EmptyState
            icon={BarChart3}
            title={emptyTitle}
            description={emptyDescription}
            className="py-10"
          />
        ) : (
          children
        )}
      </CardContent>
    </Card>
  );
}
