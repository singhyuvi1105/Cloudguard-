"use client";

import * as React from "react";
import { ThemeProvider as NextThemesProvider } from "next-themes";
import { Toaster } from "sonner";
import { AuthProvider } from "@/hooks/use-auth";
import { DatasetScopeProvider } from "@/hooks/use-dataset-scope";

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <NextThemesProvider
      attribute="class"
      defaultTheme="dark"
      enableSystem
      disableTransitionOnChange
    >
      <AuthProvider>
        <DatasetScopeProvider>
          {children}
          <Toaster position="top-right" richColors closeButton />
        </DatasetScopeProvider>
      </AuthProvider>
    </NextThemesProvider>
  );
}
