import React, { createContext, useContext, useState } from "react";
import type { UserProfile } from "../types/api";

interface AppSessionContextValue {
  user: UserProfile;
  isDemoMode: boolean;
  setDemoMode: (enabled: boolean) => void;
  refreshUser: () => Promise<void>;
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

  const setDemoMode = (enabled: boolean) => {
    sessionStorage.setItem("cloudpulse_demo_mode", String(enabled));
    setIsDemoMode(enabled);
  };

  return (
    <AppSessionContext.Provider value={{ user, isDemoMode, setDemoMode, refreshUser }}>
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
