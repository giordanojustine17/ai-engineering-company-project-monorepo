'use client';

import { useRouter } from 'next/navigation';
import { useCallback } from 'react';
import { completeAuthentication } from './completeAuthentication';
import { useAuth } from '../authContext';

export function useAuthenticatedDashboardRedirect() {
  const router = useRouter();
  const { refreshUser } = useAuth();

  return useCallback(async () => {
    await completeAuthentication(refreshUser, () => router.replace('/'));
  }, [refreshUser, router]);
}
