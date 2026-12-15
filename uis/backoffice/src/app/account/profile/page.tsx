'use client';

import Link from 'next/link';
import { useCallback } from 'react';
import { AccountProfile } from '../../../components/AccountProfile';
import type { User } from '../../../authTypes';
import { ProtectedPage } from '../../ProtectedPage';
import { useAuth } from '../../../authContext';

export default function AccountProfilePage() {
  const { updateUser } = useAuth();
  const handleSaved = useCallback((user: User) => updateUser(user), [updateUser]);

  return (
    <main className="auth-page">
      <ProtectedPage>
        <p className="auth-route-link"><Link href="/account/change-password">Change password</Link></p>
        <AccountProfile onSaved={handleSaved} />
        <p className="auth-route-link"><Link href="/">Return to dashboard</Link></p>
      </ProtectedPage>
    </main>
  );
}
