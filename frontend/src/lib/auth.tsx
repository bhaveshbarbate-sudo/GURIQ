"use client";

import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import {
  getMe,
  hasToken,
  login,
  logout,
  refreshAccessToken,
  removeToken,
  restoreToken,
  setToken,
  signup,
} from "./api";
import { UserResponse } from "./types";

type AuthStatus = "loading" | "authenticated" | "unauthenticated";

interface AuthContextValue {
  user: UserResponse | null;
  status: AuthStatus;
  login: (email: string, password: string) => Promise<void>;
  signup: (email: string, password: string, fullName?: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

async function fetchMe(): Promise<UserResponse | null> {
  // If we don't have an access token, attempt to restore the session
  // using the sessionStorage token or HttpOnly refresh cookie before giving up.
  if (!hasToken()) {
    try {
      const refreshedToken = await refreshAccessToken();
      if (refreshedToken) {
        setToken(refreshedToken);
      } else {
        return null;
      }
    } catch {
      return null;
    }
  }
  try {
    return await getMe();
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserResponse | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");

  const applyAuthResult = useCallback((me: UserResponse | null) => {
    if (me) {
      setUser(me);
      setStatus("authenticated");
    } else {
      setUser(null);
      setStatus("unauthenticated");
    }
  }, []);

  const refresh = useCallback(async () => {
    // On refresh failure (e.g., refresh token expired/revoked),
    // fetchMe will return null and we go to unauthenticated state.
    applyAuthResult(await fetchMe());
  }, [applyAuthResult]);

  useEffect(() => {
    // Restore token from sessionStorage on initialization
    restoreToken();

    let cancelled = false;
    fetchMe().then((me) => {
      if (!cancelled) {
        applyAuthResult(me);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [applyAuthResult]);

  // When any API call reports an expired/invalid token, drop the session.
  // Protected routes will then redirect to /login by themselves.
  useEffect(() => {
    const onUnauthorized = () => applyAuthResult(null);
    window.addEventListener("guriq:unauthorized", onUnauthorized);
    return () => window.removeEventListener("guriq:unauthorized", onUnauthorized);
  }, [applyAuthResult]);

  const handleLogin = useCallback(
    async (email: string, password: string) => {
      const response = await login({ email, password });
      setToken(response.access_token);
      await refresh();
    },
    [refresh]
  );

  const handleSignup = useCallback(
    async (email: string, password: string, fullName?: string) => {
      const response = await signup({ email, password, full_name: fullName });
      setToken(response.access_token);
      await refresh();
    },
    [refresh]
  );

  const handleLogout = useCallback(async () => {
    // Call the backend to revoke the refresh token and clear the cookie
    await logout();
    removeToken();
    setUser(null);
    setStatus("unauthenticated");
  }, []);

  const value = useMemo(
    () => ({
      user,
      status,
      login: handleLogin,
      signup: handleSignup,
      logout: handleLogout,
      refresh,
    }),
    [user, status, handleLogin, handleSignup, handleLogout, refresh]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}

export function useIsAuthenticated(): boolean {
  const { status } = useAuth();
  return status === "authenticated";
}
