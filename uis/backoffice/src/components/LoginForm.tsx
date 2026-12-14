'use client';

import Link from 'next/link';
import { useRef, useState, type FormEvent } from 'react';
import { authApi } from '../authApi';
import { validatePasswordLength } from '../passwordPolicy';

export interface LoginFormProps {
  onAuthenticated: () => void | Promise<void>;
}

export function loginErrorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : '';
  if (/incorrect email or password|invalid credentials/i.test(message)) {
    return 'The email or password is incorrect.';
  }
  return 'Unable to sign in. Check your connection and try again. If you forgot your password, use the recovery link above.';
}

/** Reusable login form; routing is left to the embedding application. */
export function LoginForm({ onAuthenticated }: LoginFormProps) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const submitting = useRef(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    setError('');
    const normalizedEmail = email.trim();
    if (!normalizedEmail || !password) {
      setError('Enter your email and password.');
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(normalizedEmail)) {
      setError('Enter a valid email address.');
      return;
    }
    const passwordError = validatePasswordLength(password);
    if (passwordError) {
      setError(passwordError);
      return;
    }

    submitting.current = true;
    setLoading(true);
    try {
      await authApi.login({ email: normalizedEmail, password });
      setPassword('');
      await onAuthenticated();
    } catch (caught: unknown) {
      setError(loginErrorMessage(caught));
    } finally {
      submitting.current = false;
      setLoading(false);
    }
  }

  return (
    <section className="auth-panel" aria-labelledby="login-heading">
      <header className="auth-heading">
        <span className="section-kicker">WELCOME BACK</span>
        <h1 id="login-heading">Sign in to Brasaland</h1>
        <p>Use your account email and password to continue.</p>
      </header>
      <form className="auth-form" onSubmit={submit} noValidate>
        <label className="form-field" htmlFor="login-email">
          <span>Email</span>
          <input id="login-email" name="email" type="email" autoComplete="email" required value={email}
            onChange={(event) => setEmail(event.target.value)} />
        </label>
        <label className="form-field" htmlFor="login-password">
          <span>Password</span>
          <input id="login-password" name="password" type="password" autoComplete="current-password" required value={password}
            onChange={(event) => setPassword(event.target.value)} />
        </label>
        <p className="login-recovery-link"><Link href="/forgot-password">Forgot your password?</Link></p>
        {error && <div className="form-error" role="alert"><span aria-hidden="true">!</span>{error}</div>}
        <button className="button button-primary auth-submit" type="submit" disabled={loading}>
          {loading ? <><span className="button-spinner" aria-hidden="true" /> Signing in…</> : 'Sign in'}
        </button>
      </form>
    </section>
  );
}

export default LoginForm;