'use client';

import Link from 'next/link';
import { ChangePasswordForm } from '../../../components/ChangePasswordForm';
import { ProtectedPage } from '../../ProtectedPage';

export default function ChangePasswordPage() {
  return (
    <main className="auth-page">
      <ProtectedPage>
        <ChangePasswordForm />
        <p className="auth-route-link"><Link href="/">Return to dashboard</Link></p>
      </ProtectedPage>
    </main>
  );
}
