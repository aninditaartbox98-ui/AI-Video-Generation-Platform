"use client";

import { createContext, useContext, useEffect, useMemo, useState } from "react";

export interface AuthUser {
  user_id: string;
  name: string;
  email: string;
  credits: number;
  created_at: string;
}

interface AuthContextValue {
  user: AuthUser | null;
  status: "loading" | "authenticated" | "unauthenticated";
  login: (apiKey: string) => Promise<AuthUser>;
  signup: (name: string, email: string) => Promise<{ raw_key: string; message: string; user: AuthUser }>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function getErrorMessage(error: unknown) {
  if (error instanceof Error) return error.message;
  return String(error);
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [status, setStatus] = useState<"loading" | "authenticated" | "unauthenticated">("loading");

  useEffect(() => {
    let cancelled = false;

    async function loadUser() {
      try {
        // 5-second timeout — if /api/auth/me hangs, don't block the UI forever
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 5000);

        const response = await fetch("/api/auth/me", {
          method: "GET",
          credentials: "include",
          signal: controller.signal,
        });
        clearTimeout(timeout);

        if (!response.ok) {
          if (!cancelled) {
            setUser(null);
            setStatus("unauthenticated");
          }
          return;
        }

        const data = await response.json();
        if (!cancelled) {
          setUser(data);
          setStatus("authenticated");
        }
      } catch {
        // Network error, timeout, or abort — treat as unauthenticated
        if (!cancelled) {
          setUser(null);
          setStatus("unauthenticated");
        }
      }
    }

    loadUser();
    return () => {
      cancelled = true;
    };
  }, []);

  const login = async (apiKey: string): Promise<AuthUser> => {
    const response = await fetch("/api/auth/login", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ apiKey }),
    });

    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error((body as { detail?: string }).detail ?? `Login failed (${response.status})`);
    }

    const data: AuthUser = await response.json();
    setUser(data);
    setStatus("authenticated");
    return data;
  };

  const signup = async (name: string, email: string): Promise<{ raw_key: string; message: string; user: AuthUser }> => {
    const response = await fetch("/api/auth/signup", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, email }),
    });

    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error((body as { detail?: string }).detail ?? `Signup failed (${response.status})`);
    }

    const data = await response.json();
    setUser(data as AuthUser);
    setStatus("authenticated");
    return data as { raw_key: string; message: string; user: AuthUser };
  };

  const logout = async (): Promise<void> => {
    await fetch("/api/auth/logout", { method: "POST", credentials: "include" });
    setUser(null);
    setStatus("unauthenticated");
  };

  const value = useMemo(
    () => ({ user, status, login, signup, logout }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [user, status]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return context;
}
