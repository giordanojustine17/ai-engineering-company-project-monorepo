'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useRef, useState, type FormEvent } from 'react';
import { authApi, AuthApiError } from '../authApi';
import { validatePasswordLength } from '../passwordPolicy';

export function validateResetPassword(password: string, confirmation: string): string {
  if (!password) return 'Enter a new password.';
  const passwordError = validatePasswordLength(password);
  if (passwordError) return passwordError;
  if (!confirmation) return 'Confirm your new password.';
  if (password !== confirmation) return 'The passwords do not match.';
  return '';
}

interface ResetPasswordFormProps {
  token: string | null;
}

/** Public one-time password reset form. The reset token is kept only in memory. */
export function ResetPasswordForm({ token }: ResetPasswordFormProps) {
  const router = useRouter();
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [error, setError] = useState(token ? '' : 'This reset link is missing its token. Request a new one to continue.');
  const [invalidToken, setInvalidToken] = useState(!token);
  const [loading, setLoading] = useState(false);
  const submitting = useRef(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || !token) return;

    setError('');
    const validationError = validateResetPassword(password, confirmation);
    if (validationError) {
      setInvalidToken(false);
      setError(validationError);
      return;
    }

    submitting.current = true;
    setLoading(true);
    try {
      await authApi.resetPassword(token, password);
      setPassword('');
      setConfirmation('');
      // Never carry the reset token into the login URL.
      router.replace('/login?passwordReset=success');
    } catch (caught: unknown) {
      if (caught instanceof AuthApiError && (caught.status === 400 || caught.status === 422)) {
        setInvalidToken(true);
        setError('This reset link is invalid, expired, or has already been used. Request a new one to continue.');
      } else if (caught instanceof AuthApiError) {
        setInvalidToken(false);
        setError('We couldn’t reset your password right now. Please try again.');
      } else {
        setInvalidToken(false);
        setError('Unable to connect. Check your connection and try again.');
      }
    } finally {
      submitting.current = false;
      setLoading(false);
    }
  }

  return (
    <section className="auth-panel" aria-labelledby="reset-password-heading">
      <header className="auth-heading">
        <span className="section-kicker">ACCOUNT RECOVERY</span>
        <h1 id="reset-password-heading">Set a new password</h1>
        <p>Choose a new password for your Brasaland account.</p>
      </header>
      <form className="auth-form" onSubmit={submit} noValidate>
        <label className="form-field" htmlFor="reset-password-new">
          <span>New password</span>
          <input id="reset-password-new" name="new-password" type="password" autoComplete="new-password" required
            value={password} disabled={!token || loading} aria-invalid={Boolean(error)}
            onChange={(event) => setPassword(event.target.value)} />
        </label>
        <label className="form-field" htmlFor="reset-password-confirm">
          <span>Confirm new password</span>
          <input id="reset-password-confirm" name="confirm-password" type="password" autoComplete="new-password" required
            value={confirmation} disabled={!token || loading} aria-invalid={Boolean(error)}
            onChange={(event) => setConfirmation(event.target.value)} />
        </label>
        {error && <div className="form-error" role="alert"><span aria-hidden="true">!</span>{error}</div>}
        <button className="button button-primary auth-submit" type="submit" disabled={!token || loading}>
          {loading ? <><span className="button-spinner" aria-hidden="true" /> Resetting password…</> : 'Reset password'}
        </button>
      </form>
      {invalidToken && <p className="auth-route-link"><Link href="/forgot-password">Request a new reset link</Link></p>}
    </section>
  );
}

export default ResetPasswordForm;
