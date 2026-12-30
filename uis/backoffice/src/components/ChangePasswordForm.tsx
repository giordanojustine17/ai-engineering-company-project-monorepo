'use client';

import Link from 'next/link';
import { useRef, useState, type FormEvent } from 'react';
import { authApi, AuthApiError } from '../authApi';
import { validatePasswordLength } from '../passwordPolicy';

interface ChangePasswordValues {
  currentPassword: string;
  newPassword: string;
  confirmPassword: string;
}

export function validateChangePassword(values: ChangePasswordValues): string {
  if (!values.currentPassword) return 'Enter your current password.';
  const currentPasswordError = validatePasswordLength(values.currentPassword);
  if (currentPasswordError) return currentPasswordError;
  if (!values.newPassword) return 'Enter a new password.';
  const newPasswordError = validatePasswordLength(values.newPassword);
  if (newPasswordError) return newPasswordError;
  if (!values.confirmPassword) return 'Confirm your new password.';
  if (values.newPassword !== values.confirmPassword) return 'The new passwords do not match.';
  return '';
}

function errorMessage(error: unknown): string {
  if (error instanceof AuthApiError && error.status === 400 && /current password is incorrect/i.test(error.message)) {
    return 'Your current password is incorrect. Check it and try again.';
  }
  if (error instanceof AuthApiError && error.status === 401) {
    return error.message || 'Your session has expired. Please sign in again.';
  }
  if (error instanceof AuthApiError) return 'We couldn’t change your password. Please try again.';
  return 'Unable to connect. Check your connection and try again.';
}

/** Change the password for the authenticated account without persisting credentials. */
export function ChangePasswordForm() {
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(false);
  const submitting = useRef(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    setError('');
    setSuccess('');

    const validationError = validateChangePassword({ currentPassword, newPassword, confirmPassword });
    if (validationError) {
      setError(validationError);
      return;
    }

    submitting.current = true;
    setLoading(true);
    try {
      await authApi.changePassword(currentPassword, newPassword);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setSuccess('Your password has been changed successfully.');
    } catch (caught: unknown) {
      setError(errorMessage(caught));
    } finally {
      submitting.current = false;
      setLoading(false);
    }
  }

  return (
    <section className="auth-panel" aria-labelledby="change-password-heading">
      <header className="auth-heading">
        <span className="section-kicker">SECURITY</span>
        <h1 id="change-password-heading">Change password</h1>
        <p>Enter your current password, then choose a new password.</p>
      </header>
      <form className="auth-form" onSubmit={submit} noValidate>
        <label className="form-field" htmlFor="change-password-current">
          <span>Current password</span>
          <input id="change-password-current" name="current-password" type="password" autoComplete="current-password" required
            value={currentPassword} disabled={loading} onChange={(event) => setCurrentPassword(event.target.value)} />
        </label>
        <label className="form-field" htmlFor="change-password-new">
          <span>New password</span>
          <input id="change-password-new" name="new-password" type="password" autoComplete="new-password" required
            value={newPassword} disabled={loading} onChange={(event) => setNewPassword(event.target.value)} />
        </label>
        <label className="form-field" htmlFor="change-password-confirm">
          <span>Confirm new password</span>
          <input id="change-password-confirm" name="confirm-password" type="password" autoComplete="new-password" required
            value={confirmPassword} disabled={loading} onChange={(event) => setConfirmPassword(event.target.value)} />
        </label>
        {error && <div className="form-error" role="alert"><span aria-hidden="true">!</span>{error}</div>}
        {success && <div className="form-success" role="status">{success}</div>}
        <button className="button button-primary auth-submit" type="submit" disabled={loading}>
          {loading ? <><span className="button-spinner" aria-hidden="true" /> Changing password…</> : 'Change password'}
        </button>
      </form>
      <p className="auth-route-link"><Link href="/account/profile">Back to account profile</Link></p>
    </section>
  );
}

export default ChangePasswordForm;
