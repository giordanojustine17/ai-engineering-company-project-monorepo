'use client';

import Link from 'next/link';
import { RegisterForm } from '../../components/RegisterForm';
import { useAuthenticatedDashboardRedirect } from '../AuthCompletionHandler';

export default function RegisterPage() {
  const completion = useAuthenticatedDashboardRedirect();

  return (
    <main className="auth-page">
      <RegisterForm onAuthenticated={() => { completion.clearMessage(); return completion.complete(); }} />
      {completion.loading && <p role="status">Verifying your session…</p>}
      {completion.success && <p role="status">Sign-in successful. Redirecting…</p>}
      {completion.message && <div role="alert">{completion.message} <Link href="/login">Sign in</Link> or try again; your account will not be created again.</div>}
      <p className="auth-route-link">Already have an account? <Link href="/login">Sign in</Link></p>
    </main>
  );
}
