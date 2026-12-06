import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { api, tokenStore } from "../api/client";
import type { User } from "../api/types";

interface AuthContextValue {
  user: User | null;
  ready: boolean;
  login: (username: string, password: string) => Promise<void>;
  register: (payload: Record<string, string>) => Promise<void>;
  logout: () => Promise<void>;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(() => tokenStore.getUser());
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const boot = async () => {
      if (tokenStore.getAccess()) {
        try {
          const { data } = await api.get<User>("/auth/me/");
          setUser(data);
          const stored = tokenStore.getUser();
          if (stored) tokenStore.set(tokenStore.getAccess()!, tokenStore.getRefresh() || "", data);
        } catch {
          /* interceptor handles refresh/logout */
        }
      }
      setReady(true);
    };
    boot();
  }, []);

  const login = async (username: string, password: string) => {
    const { data } = await api.post("/auth/token/", { username, password });
    tokenStore.set(data.access, data.refresh, data.user);
    setUser(data.user);
  };

  const register = async (payload: Record<string, string>) => {
    await api.post("/auth/register/", payload);
    await login(payload.username, payload.password);
  };

  const logout = async () => {
    const refresh = tokenStore.getRefresh();
    try {
      if (refresh) await api.post("/auth/logout/", { refresh });
    } catch {
      /* ignore */
    }
    tokenStore.clear();
    setUser(null);
  };

  const refreshMe = async () => {
    const { data } = await api.get<User>("/auth/me/");
    setUser(data);
    const access = tokenStore.getAccess();
    const refresh = tokenStore.getRefresh();
    if (access && refresh) tokenStore.set(access, refresh, data);
  };

  const value = useMemo(
    () => ({ user, ready, login, register, logout, refreshMe }),
    [user, ready]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
