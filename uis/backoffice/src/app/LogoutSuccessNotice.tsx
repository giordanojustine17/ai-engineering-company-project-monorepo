'use client';

import { useSearchParams } from 'next/navigation';

export function LogoutSuccessNotice() {
  const searchParams = useSearchParams();
  if (searchParams.get('loggedOut') !== 'success') return null;
  return <div className="form-success" role="status">You have been signed out successfully.</div>;
}