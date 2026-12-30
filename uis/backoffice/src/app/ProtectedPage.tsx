'use client';

import { useCallback, type ReactNode } from 'react';
import { useRouter } from 'next/navigation';
import { AuthGuard } from '../components/AuthGuard';

export function ProtectedPage({ children }: { children: ReactNode }) {
  const router = useRouter();
  const redirectToLogin = useCallback(() => router.replace('/login'), [router]);

  return (
    <AuthGuard
      onUnauthenticated={redirectToLogin}
      loadingFallback={<div className="auth-panel" role="status" aria-busy="true">Validating your session…</div>}
      errorFallback={(error, retry) => (
        <section className="auth-panel" aria-labelledby="session-error-heading">
          <div className="section-kicker">SESSION CHECK</div>
          <h1 id="session-error-heading">Couldn’t verify your session</h1>
          <p role="alert">{error.message || 'Check your connection and try again.'}</p>
          <button className="button button-primary" type="button" onClick={() => { void retry(); }}>
            Try again
          </button>
        </section>
      )}
      unauthenticatedFallback={<div className="auth-panel" role="status">Redirecting to sign in…</div>}
    >
      {children}
    </AuthGuard>
  );
}
