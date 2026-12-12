'use client';

import Link from 'next/link';
import { LoginForm } from '../../components/LoginForm';
import { useAuthenticatedDashboardRedirect } from '../AuthCompletionHandler';

export default function LoginPage() {
  const completeAuthentication = useAuthenticatedDashboardRedirect();

  return (
    <main className="auth-page">
      <LoginForm onAuthenticated={() => { void completeAuthentication(); }} />
      <p className="auth-route-link">New to Brasaland? <Link href="/register">Create an account</Link></p>
    </main>
  );
}
