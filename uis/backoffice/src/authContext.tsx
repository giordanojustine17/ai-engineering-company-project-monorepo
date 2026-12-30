"use client";

import {
  createContext, useCallback, useContext, useEffect, useState, useSyncExternalStore,
  type ReactNode,
} from 'react';
import { AuthSessionManager, type AuthSessionSnapshot } from './authSession';

interface AuthContextValue {
  snapshot: AuthSessionSnapshot;
  manager: AuthSessionManager;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export interface AuthProviderProps {
  children: ReactNode;
  /** Optional manager injection for tests or application-specific auth API adapters. */
  sessionManager?: AuthSessionManager;
}

/** Wrap an application once to provide framework-neutral session state. */
export function AuthProvider({ children, sessionManager }: AuthProviderProps) {
  const [manager] = useState(() => sessionManager ?? new AuthSessionManager());
  const snapshot = useSyncExternalStore(manager.subscribe, manager.getSnapshot, manager.getSnapshot);

  useEffect(() => {
    manager.start();
    return () => manager.stop();
  }, [manager]);

  return <AuthContext.Provider value={{ snapshot, manager }}>{children}</AuthContext.Provider>;
}

/** Read the session and actions from an enclosing AuthProvider. */
export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside an AuthProvider.');
  const refreshUser = useCallback(async () => {
    const user = await context.manager.refreshUser();
    const latest = context.manager.getSnapshot();
    if (!user && latest.error) throw latest.error;
    return user;
  }, [context.manager]);
  const logout = useCallback(() => context.manager.logout(), [context.manager]);
  const updateUser = useCallback((user: NonNullable<AuthSessionSnapshot['user']>) => {
    context.manager.updateUser(user);
  }, [context.manager]);
  return {
    ...context.snapshot,
    refreshUser,
    logout,
    updateUser,
  };
}

export default AuthProvider;
