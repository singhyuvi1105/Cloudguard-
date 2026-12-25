"use client";

import * as React from "react";
import type { DatasetScope } from "@/types";

interface DatasetScopeContextValue {
  scope: DatasetScope;
  setScope: (scope: DatasetScope) => void;
  toggleScope: () => void;
}

const DatasetScopeContext = React.createContext<DatasetScopeContextValue | null>(
  null
);

export function DatasetScopeProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const [scope, setScope] = React.useState<DatasetScope>("demo");

  const value = React.useMemo(
    () => ({
      scope,
      setScope,
      toggleScope: () =>
        setScope((prev) => (prev === "demo" ? "real" : "demo")),
    }),
    [scope]
  );

  return (
    <DatasetScopeContext.Provider value={value}>
      {children}
    </DatasetScopeContext.Provider>
  );
}

export function useDatasetScope() {
  const ctx = React.useContext(DatasetScopeContext);
  if (!ctx) {
    throw new Error("useDatasetScope must be used within DatasetScopeProvider");
  }
  return ctx;
}
