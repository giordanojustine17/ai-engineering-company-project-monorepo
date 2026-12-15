'use client';

import Link from 'next/link';
import { Suspense } from 'react';
import { LoginForm } from '../../components/LoginForm';
import { LogoutSuccessNotice } from '../LogoutSuccessNotice';
import { PasswordResetSuccessNotice } from '../../components/PasswordResetSuccessNotice';
import { useAuthenticatedDashboardRedirect } from '../AuthCompletionHandler';

export default function LoginPage() {
  const completion = useAuthenticatedDashboardRedirect();

  return (
    <main className="auth-page">
      <Suspense fallback={null}>
        <PasswordResetSuccessNotice />
        <LogoutSuccessNotice />
      </Suspense>
      <LoginForm onAuthenticated={() => { completion.clearMessage(); return completion.complete(); }} />
      {completion.loading && <p role="status">Verifying your session…</p>}
      {completion.success && <p role="status">Sign-in successful. Redirecting…</p>}
      {completion.message && <div role="alert">{completion.message} <Link href="/login">Try again</Link> or <Link href="/forgot-password">reset your password</Link>.</div>}
      <p className="auth-route-link">New to Brasaland? <Link href="/register">Create an account</Link></p>
    </main>
  );
}
