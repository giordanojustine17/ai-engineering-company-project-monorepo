'use client';

import { useEffect, useRef, useState } from 'react';
import { authApi } from '../authApi';
import type { User } from '../authTypes';
import { profileFieldErrors, toProfilePayload, validateProfile, type EditableProfile, type ProfileErrors, type ProfileField } from '../accountProfileActions';

export interface AccountProfileProps {
  /** Optional notification when a profile is saved successfully. */
  onSaved?: (user: User) => void;
}

function profileValues(user: User): EditableProfile {
  return {
    name: user.profile?.name ?? '',
    phone: user.profile?.phone ?? '',
    address: user.profile?.address ?? '',
  };
}

function messageFrom(error: unknown): string {
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.';
}

/** Displays and edits the current user's profile without making routing assumptions. */
export function AccountProfile({ onSaved }: AccountProfileProps) {
  const [user, setUser] = useState<User | null>(null);
  const [form, setForm] = useState<EditableProfile>({ name: '', phone: '', address: '' });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [saveError, setSaveError] = useState('');
  const [fieldErrors, setFieldErrors] = useState<ProfileErrors>({});
  const [success, setSuccess] = useState('');
  const [loadAttempt, setLoadAttempt] = useState(0);
  const savingLock = useRef(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setLoadError('');
    authApi.getCurrentUser()
      .then((currentUser) => {
        if (cancelled) return;
        setUser(currentUser);
        setForm(profileValues(currentUser));
      })
      .catch((error: unknown) => {
        if (!cancelled) setLoadError(messageFrom(error));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [loadAttempt]);

  function updateField(field: ProfileField, value: string) {
    setForm((current) => ({ ...current, [field]: value }));
    setFieldErrors((current) => ({ ...current, [field]: undefined }));
    setSaveError('');
    setSuccess('');
  }

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (savingLock.current || !user) return;
    setFieldErrors({});
    setSaveError('');
    setSuccess('');

    const validation = validateProfile(form);
    if (Object.keys(validation).length > 0) {
      setFieldErrors(validation);
      return;
    }

    savingLock.current = true;
    setSaving(true);
    try {
      const updatedProfile = await authApi.updateCurrentProfile(toProfilePayload(form));
      const updatedUser: User = { ...user, profile: updatedProfile };
      setUser(updatedUser);
      setForm(profileValues(updatedUser));
      setSuccess('Your profile was saved.');
      onSaved?.(updatedUser);
    } catch (error: unknown) {
      const message = messageFrom(error);
      const backendErrors = profileFieldErrors(message);
      if (Object.keys(backendErrors).length > 0) setFieldErrors(backendErrors);
      setSaveError(message);
    } finally {
      savingLock.current = false;
      setSaving(false);
    }
  }

  if (loading) {
    return <section className="auth-panel profile-panel" aria-labelledby="profile-heading" aria-busy="true">
      <h1 id="profile-heading">Account profile</h1>
      <div className="state-message"><span className="spinner" aria-hidden="true" /><p>Loading your profile…</p></div>
    </section>;
  }

  if (loadError || !user) {
    return <section className="auth-panel profile-panel" aria-labelledby="profile-heading">
      <h1 id="profile-heading">Account profile</h1>
      <div className="form-error" role="alert"><span aria-hidden="true">!</span>{loadError || 'Unable to load your account.'}</div>
      <button className="button button-secondary" type="button" onClick={() => setLoadAttempt((attempt) => attempt + 1)}>Try again</button>
    </section>;
  }

  function fieldError(field: ProfileField) {
    return fieldErrors[field]
      ? <small className="auth-field-error" id={`profile-${field}-error`}>{fieldErrors[field]}</small>
      : null;
  }

  return (
    <section className="auth-panel profile-panel" aria-labelledby="profile-heading">
      <header className="auth-heading">
        <span className="section-kicker">YOUR ACCOUNT</span>
        <h1 id="profile-heading">Account profile</h1>
        <p>View your account email and update your contact details.</p>
      </header>
      <form className="auth-form" onSubmit={save} noValidate>
        <label className="form-field" htmlFor="profile-email">
          <span>Email</span>
          <input id="profile-email" name="email" type="email" autoComplete="email" value={user.email} readOnly aria-readonly="true" />
          <small className="profile-hint">Email address cannot be changed here.</small>
        </label>
        <label className="form-field" htmlFor="profile-name">
          <span>Name</span>
          <input id="profile-name" name="name" type="text" autoComplete="name" value={form.name}
            aria-invalid={Boolean(fieldErrors.name)} aria-describedby={fieldErrors.name ? 'profile-name-error' : undefined}
            onChange={(event) => updateField('name', event.target.value)} />
          {fieldError('name')}
        </label>
        <label className="form-field" htmlFor="profile-phone">
          <span>Phone</span>
          <input id="profile-phone" name="phone" type="tel" autoComplete="tel" value={form.phone}
            aria-invalid={Boolean(fieldErrors.phone)} aria-describedby={fieldErrors.phone ? 'profile-phone-error' : undefined}
            onChange={(event) => updateField('phone', event.target.value)} />
          {fieldError('phone')}
        </label>
        <label className="form-field" htmlFor="profile-address">
          <span>Address</span>
          <input id="profile-address" name="address" type="text" autoComplete="street-address" value={form.address}
            aria-invalid={Boolean(fieldErrors.address)} aria-describedby={fieldErrors.address ? 'profile-address-error' : undefined}
            onChange={(event) => updateField('address', event.target.value)} />
          {fieldError('address')}
        </label>
        {saveError && <div className="form-error" role="alert"><span aria-hidden="true">!</span>{saveError}</div>}
        {success && <div className="form-success" role="status">{success}</div>}
        <button className="button button-primary auth-submit" type="submit" disabled={saving}>
          {saving ? <><span className="button-spinner" aria-hidden="true" /> Saving profile…</> : 'Save changes'}
        </button>
      </form>
    </section>
  );
}

export default AccountProfile;