"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { apiGet, setCsrfToken } from "@/lib/client/api";

interface AuthState {
  ready: boolean;
  setupRequired: boolean;
  authenticated: boolean;
  csrf: string | null;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside Providers");
  return ctx;
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { refetchOnWindowFocus: false, retry: 1, staleTime: 10_000 },
        },
      }),
  );
  const [state, setState] = useState<Omit<AuthState, "refresh">>({
    ready: false,
    setupRequired: false,
    authenticated: false,
    csrf: null,
  });

  const lastRequest = useRef(0);
  const refresh = useCallback(async () => {
    const id = ++lastRequest.current;
    try {
      const data = await apiGet<{ setupRequired: boolean; authenticated: boolean; csrf: string | null }>(
        "/api/auth/status",
      );
      if (lastRequest.current !== id) return;
      setCsrfToken(data.csrf);
      setState({ ready: true, setupRequired: data.setupRequired, authenticated: data.authenticated, csrf: data.csrf });
    } catch {
      if (lastRequest.current !== id) return;
      setCsrfToken(null);
      setState({ ready: true, setupRequired: false, authenticated: false, csrf: null });
    }
  }, []);

  useEffect(() => {
    const timer = setTimeout(refresh, 0);
    return () => clearTimeout(timer);
  }, [refresh]);

  const value = useMemo<AuthState>(() => ({ ...state, refresh }), [state, refresh]);

  return (
    <QueryClientProvider client={queryClient}>
      <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
    </QueryClientProvider>
  );
}
