'use client';

import { Suspense, useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { ResetPasswordForm } from '../../components/ResetPasswordForm';
import { removeResetTokenFromUrl } from '../../resetPasswordUrl';

function ResetPasswordContent() {
  const searchParams = useSearchParams();
  const [token] = useState<string | null>(() => {
    const value = searchParams.get('token');
    return value && value.trim() ? value : null;
  });

  useEffect(() => {
    // Keep the captured credential in component memory, not browser history.
    removeResetTokenFromUrl();
  }, []);

  return <ResetPasswordForm token={token} />;
}

export default function ResetPasswordPage() {
  return (
    <main className="auth-page">
      <Suspense fallback={<section className="auth-panel" aria-busy="true">Loading reset form…</section>}>
        <ResetPasswordContent />
      </Suspense>
    </main>
  );
}
