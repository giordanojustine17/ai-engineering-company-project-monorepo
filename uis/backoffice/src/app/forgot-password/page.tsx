'use client';

import Link from 'next/link';
import { ForgotPasswordForm } from '../../components/ForgotPasswordForm';

export default function ForgotPasswordPage() {
  return (
    <main className="auth-page">
      <ForgotPasswordForm />
      <p className="auth-route-link"><Link href="/login">Back to sign in</Link></p>
    </main>
  );
}
