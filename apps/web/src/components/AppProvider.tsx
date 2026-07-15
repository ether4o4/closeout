"use client";
import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { AuthStatus } from "@/lib/types";
import { api } from "@/lib/api";
import Onboarding from "@/components/Onboarding";
import Shell from "@/components/Shell";
import { Loading } from "@/components/ui";

type Scope = "live" | "demo";

interface AppCtx {
  auth: AuthStatus | null;
  scope: Scope;
  demo: boolean;
  setScope: (s: Scope) => void;
  refresh: () => Promise<void>;
  vaultUnlocked: boolean;
  refreshVault: () => Promise<void>;
}

const Ctx = createContext<AppCtx>(null as any);
export const useApp = () => useContext(Ctx);

export default function AppProvider({ children }: { children: React.ReactNode }) {
  const [auth, setAuth] = useState<AuthStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [scope, setScopeState] = useState<Scope>("live");
  const [vaultUnlocked, setVaultUnlocked] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const s = await api.authStatus();
      setAuth(s);
      setVaultUnlocked(s.vault_unlocked);
    } catch {
      setAuth({ authenticated: false, owner_exists: false, vault_unlocked: false, user: null });
    } finally {
      setLoading(false);
    }
  }, []);

  const refreshVault = useCallback(async () => {
    try {
      const v = await api.vaultStatus();
      setVaultUnlocked(v.unlocked);
    } catch {
      setVaultUnlocked(false);
    }
  }, []);

  const setScope = useCallback((s: Scope) => {
    setScopeState(s);
    try {
      localStorage.setItem("closeout_scope", s);
    } catch {}
  }, []);

  useEffect(() => {
    refresh();
    try {
      const s = localStorage.getItem("closeout_scope") as Scope | null;
      if (s) setScopeState(s);
    } catch {}
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }
  }, [refresh]);

  if (loading) return <Loading label="Starting CLOSEOUT…" />;

  if (!auth?.authenticated) {
    return <Onboarding ownerExists={auth?.owner_exists ?? false} onDone={refresh} />;
  }

  return (
    <Ctx.Provider value={{ auth, scope, demo: scope === "demo", setScope, refresh, vaultUnlocked, refreshVault }}>
      <Shell>{children}</Shell>
    </Ctx.Provider>
  );
}
