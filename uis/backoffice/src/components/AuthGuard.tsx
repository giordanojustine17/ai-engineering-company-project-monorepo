'use client';

import { useEffect, useRef, type ReactNode } from 'react';
import { useAuth } from '../authContext';

export interface AuthGuardProps {
  children: ReactNode;
  /** Let the host app navigate to its own login screen; no router is assumed. */
  onUnauthenticated?: () => void;
  loadingFallback?: ReactNode;
  errorFallback?: (error: Error, retry: () => Promise<unknown>) => ReactNode;
  unauthenticatedFallback?: ReactNode;
}

/** Render protected children only after a saved session has been validated. */
export function AuthGuard({
  children,
  onUnauthenticated,
  loadingFallback = <div role="status" aria-busy="true">Validating your session…</div>,
  errorFallback,
  unauthenticatedFallback = null,
}: AuthGuardProps) {
  const { status, error, isAuthenticated, refreshUser } = useAuth();
  const redirectIssued = useRef(false);

  useEffect(() => {
    if (status === 'authenticated') {
      redirectIssued.current = false;
    } else if (status === 'unauthenticated' && onUnauthenticated && !redirectIssued.current) {
      redirectIssued.current = true;
      onUnauthenticated();
    }
  }, [status, onUnauthenticated]);

  if (status === 'loading') return <>{loadingFallback}</>;
  if (status === 'error') {
    return <>{errorFallback
      ? errorFallback(error ?? new Error('Unable to validate your session.'), refreshUser)
      : <div role="alert">Could not verify your session. Check your connection and try again.</div>}
    </>;
  }
  if (!isAuthenticated) return <>{unauthenticatedFallback}</>;
  return <>{children}</>;
}

export default AuthGuard;
