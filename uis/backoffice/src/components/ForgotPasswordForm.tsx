'use client';

import { useRef, useState, type FormEvent } from 'react';
import { authApi, AuthApiError } from '../authApi';

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function validateForgotPasswordEmail(email: string): string {
  if (!email.trim()) return 'Enter your email address.';
  if (!EMAIL_PATTERN.test(email.trim())) return 'Enter a valid email address.';
  return '';
}

/** Public password-recovery request form; the API response never reveals account existence. */
export function ForgotPasswordForm() {
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const submitting = useRef(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || submitted) return;

    setError('');
    const normalizedEmail = email.trim();
    const validationError = validateForgotPasswordEmail(normalizedEmail);
    if (validationError) {
      setError(validationError);
      return;
    }

    submitting.current = true;
    setLoading(true);
    try {
      await authApi.forgotPassword(normalizedEmail);
      setSubmitted(true);
    } catch (caught: unknown) {
      if (caught instanceof AuthApiError) {
        setError(caught.status === 429
          ? 'Too many requests. Please wait a moment and try again.'
          : 'We couldn’t process your request. Please try again.');
      } else {
        setError('Unable to connect. Check your connection and try again.');
      }
    } finally {
      submitting.current = false;
      setLoading(false);
    }
  }

  return (
    <section className="auth-panel" aria-labelledby="forgot-password-heading">
      <header className="auth-heading">
        <span className="section-kicker">ACCOUNT RECOVERY</span>
        <h1 id="forgot-password-heading">Forgot your password?</h1>
        <p>Enter your account email and we’ll send you a reset link if it’s registered.</p>
      </header>
      <form className="auth-form" onSubmit={submit} noValidate>
        <label className="form-field" htmlFor="forgot-password-email">
          <span>Email</span>
          <input id="forgot-password-email" name="email" type="email" autoComplete="email" required
            value={email} disabled={loading || submitted} aria-invalid={Boolean(error && !submitted)}
            onChange={(event) => setEmail(event.target.value)} />
        </label>
        {error && <div className="form-error" role="alert"><span aria-hidden="true">!</span>{error}</div>}
        {submitted && <div className="form-success" role="status">If that address is registered, you&apos;ll receive a link shortly.</div>}
        <button className="button button-primary auth-submit" type="submit" disabled={loading || submitted}>
          {loading ? <><span className="button-spinner" aria-hidden="true" /> Sending…</> : 'Send reset link'}
        </button>
      </form>
    </section>
  );
}

export default ForgotPasswordForm;
