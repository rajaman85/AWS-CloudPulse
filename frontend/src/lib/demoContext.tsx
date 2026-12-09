import React, { createContext, useContext, useEffect, useState } from "react";
import { api } from "./api";
import type { AccountConnectionStatus, UserProfile } from "../types/api";

interface AppSessionContextValue {
  user: UserProfile;
  isDemoMode: boolean;
  setDemoMode: (enabled: boolean) => void;
  refreshUser: () => Promise<void>;
  connectionStatus: AccountConnectionStatus | null;
  refreshConnectionStatus: () => Promise<void>;
  globalSearch: string;
  setGlobalSearch: (q: string) => void;
}

const AppSessionContext = createContext<AppSessionContextValue | null>(null);

export function AppSessionProvider({
  user,
  refreshUser,
  children,
}: {
  user: UserProfile;
  refreshUser: () => Promise<void>;
  children: React.ReactNode;
}) {
  const [isDemoMode, setIsDemoMode] = useState<boolean>(
    () => sessionStorage.getItem("cloudpulse_demo_mode") === "true"
  );
  const [connectionStatus, setConnectionStatus] = useState<AccountConnectionStatus | null>(null);
  const [globalSearch, setGlobalSearch] = useState("");

  const setDemoMode = (enabled: boolean) => {
    sessionStorage.setItem("cloudpulse_demo_mode", String(enabled));
    setIsDemoMode(enabled);
  };

  const refreshConnectionStatus = async () => {
    try {
      const status = await api.accountStatus(isDemoMode);
      setConnectionStatus(status);
    } catch {
      setConnectionStatus(null);
    }
  };

  useEffect(() => {
    refreshConnectionStatus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDemoMode, user.id]);

  return (
    <AppSessionContext.Provider
      value={{
        user,
        isDemoMode,
        setDemoMode,
        refreshUser,
        connectionStatus,
        refreshConnectionStatus,
        globalSearch,
        setGlobalSearch,
      }}
    >
      {children}
    </AppSessionContext.Provider>
  );
}

export function useAppSession(): AppSessionContextValue {
  const ctx = useContext(AppSessionContext);
  if (!ctx) {
    throw new Error("useAppSession must be used inside AppSessionProvider");
  }
  return ctx;
}
