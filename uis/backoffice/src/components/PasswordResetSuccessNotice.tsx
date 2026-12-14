'use client';

import { useSearchParams } from 'next/navigation';

export function PasswordResetSuccessNotice() {
  const searchParams = useSearchParams();
  if (searchParams.get('passwordReset') !== 'success') return null;

  return <div className="form-success" role="status">Your password has been reset. You can now sign in with your new password.</div>;
}
