'use client';

import Link from 'next/link';
import { Suspense } from 'react';
import { LoginForm } from '../../components/LoginForm';
import { PasswordResetSuccessNotice } from '../../components/PasswordResetSuccessNotice';
import { useAuthenticatedDashboardRedirect } from '../AuthCompletionHandler';

export default function LoginPage() {
  const completeAuthentication = useAuthenticatedDashboardRedirect();

  return (
    <main className="auth-page">
      <Suspense fallback={null}>
        <PasswordResetSuccessNotice />
      </Suspense>
      <LoginForm onAuthenticated={() => { void completeAuthentication(); }} />
      <p className="auth-route-link">New to Brasaland? <Link href="/register">Create an account</Link></p>
    </main>
  );
}
