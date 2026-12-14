'use client';

import { useRouter } from 'next/navigation';
import { useCallback, useState } from 'react';
import { completeAuthenticationWithFeedback } from './completeAuthentication';
import { useAuth } from '../authContext';

export function useAuthenticatedDashboardRedirect() {
  const router = useRouter();
  const { refreshUser } = useAuth();
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState('');
  const [success, setSuccess] = useState(false);

  const complete = useCallback(async () => {
    await completeAuthenticationWithFeedback(
      refreshUser,
      () => router.replace('/'),
      setLoading,
      setMessage,
      setSuccess,
    );
  }, [refreshUser, router]);

  return { complete, loading, message, success, clearMessage: () => setMessage('') };
}
