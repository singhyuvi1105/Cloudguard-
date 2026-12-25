"use client";

import * as React from "react";
import { apiRequest, setAccessToken } from "@/lib/api-client";
import type { UserRole } from "@/types";

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  theme_preference: "light" | "dark" | "system";
  is_active: boolean;
  last_login_at: string | null;
}

export interface AuthOrg {
  id: string;
  name: string;
  slug: string;
  default_currency: string;
  fiscal_month_start: number;
  anomaly_min_impact: number;
  default_dataset_scope: "real" | "demo";
}

export interface MePayload {
  user: AuthUser;
  organization: AuthOrg;
  role: UserRole;
}

interface TokenPayload {
  access_token: string;
  token_type: string;
  expires_in: number;
  me: MePayload;
}

interface AuthContextValue {
  me: MePayload | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<MePayload>;
  signup: (input: {
    full_name: string;
    org_name: string;
    email: string;
    password: string;
  }) => Promise<MePayload>;
  logout: () => Promise<void>;
  refreshSession: () => Promise<MePayload | null>;
  setMe: React.Dispatch<React.SetStateAction<MePayload | null>>;
}

const AuthContext = React.createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = React.useState<MePayload | null>(null);
  const [isLoading, setIsLoading] = React.useState(true);

  const refreshSession = React.useCallback(async (): Promise<MePayload | null> => {
    try {
      const data = await apiRequest<TokenPayload>(
        "/auth/refresh",
        { method: "POST" },
        false
      );
      setAccessToken(data.access_token);
      setMe(data.me);
      return data.me;
    } catch {
      setAccessToken(null);
      setMe(null);
      return null;
    }
  }, []);

  React.useEffect(() => {
    let active = true;
    (async () => {
      await refreshSession();
      if (active) setIsLoading(false);
    })();
    return () => {
      active = false;
    };
  }, [refreshSession]);

  const login = React.useCallback(async (email: string, password: string) => {
    const data = await apiRequest<TokenPayload>(
      "/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ email, password }),
      },
      false
    );
    setAccessToken(data.access_token);
    setMe(data.me);
    return data.me;
  }, []);

  const signup = React.useCallback(
    async (input: {
      full_name: string;
      org_name: string;
      email: string;
      password: string;
    }) => {
      const data = await apiRequest<TokenPayload>(
        "/auth/signup",
        {
          method: "POST",
          body: JSON.stringify(input),
        },
        false
      );
      setAccessToken(data.access_token);
      setMe(data.me);
      return data.me;
    },
    []
  );

  const logout = React.useCallback(async () => {
    try {
      await apiRequest<{ status: string }>(
        "/auth/logout",
        { method: "POST" },
        false
      );
    } finally {
      setAccessToken(null);
      setMe(null);
    }
  }, []);

  const value = React.useMemo(
    () => ({
      me,
      isLoading,
      isAuthenticated: me !== null,
      login,
      signup,
      logout,
      refreshSession,
      setMe,
    }),
    [me, isLoading, login, signup, logout, refreshSession]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = React.useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
