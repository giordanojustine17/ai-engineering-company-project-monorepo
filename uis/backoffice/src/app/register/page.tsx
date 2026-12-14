'use client';

import Link from 'next/link';
import { RegisterForm } from '../../components/RegisterForm';
import { useAuthenticatedDashboardRedirect } from '../AuthCompletionHandler';

export default function RegisterPage() {
  const completeAuthentication = useAuthenticatedDashboardRedirect();

  return (
    <main className="auth-page">
      <RegisterForm onAuthenticated={() => { void completeAuthentication(); }} />
      <p className="auth-route-link">Already have an account? <Link href="/login">Sign in</Link></p>
    </main>
  );
}
