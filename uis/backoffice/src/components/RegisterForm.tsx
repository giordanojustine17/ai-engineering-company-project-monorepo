'use client';

import { useRef, useState, type FormEvent } from 'react';
import { authApi } from '../authApi';
import { registerAndLogin, RegistrationSignInError } from '../authFormActions';
import type { UserRegistrationPayload } from '../authTypes';
import { validatePasswordLength } from '../passwordPolicy';

export interface RegisterFormProps {
  onAuthenticated: () => void | Promise<void>;
}

type RegistrationField = keyof UserRegistrationPayload;
type FieldErrors = Partial<Record<RegistrationField, string>>;

function formatFieldName(field: string): RegistrationField | undefined {
  const path = field.split('.');
  const candidate = path[path.length - 1];
  return candidate === 'email' || candidate === 'password' || candidate === 'name'
    || candidate === 'phone' || candidate === 'address' ? candidate : undefined;
}

export function registrationFieldErrors(message: string): FieldErrors {
  const fieldErrors: FieldErrors = {};
  for (const part of message.split('. ')) {
    const match = part.match(/^(?:(?:body|query|path)\s*→\s*)?([\w.]+):\s*(.+)/i);
    const field = match ? formatFieldName(match[1]) : undefined;
    if (field) fieldErrors[field] = `Check the ${field} field and try again.`;
  }
  return fieldErrors;
}

export function registrationErrorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : '';
  if (/HTTP 409|already exists|already registered|duplicate email/i.test(message)) {
    return 'An account with this email already exists.';
  }
  return 'Unable to create your account right now. Check your connection and try again.';
}

/** Reusable registration form with automatic sign-in after account creation. */
export function RegisterForm({ onAuthenticated }: RegisterFormProps) {
  const [form, setForm] = useState({ email: '', password: '', name: '', phone: '', address: '' });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState('');
  const [loading, setLoading] = useState(false);
  const [accountCreated, setAccountCreated] = useState(false);
  const submitting = useRef(false);

  function change(field: RegistrationField, value: string) {
    setForm((current) => ({ ...current, [field]: value }));
    setErrors((current) => ({ ...current, [field]: undefined }));
    setFormError('');
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    setErrors({});
    setFormError('');
    const normalizedEmail = form.email.trim();
    const validationErrors: FieldErrors = {};
    if (!normalizedEmail) validationErrors.email = 'Enter your email address.';
    else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(normalizedEmail)) validationErrors.email = 'Enter a valid email address.';
    if (!form.password) validationErrors.password = 'Enter a password.';
    else {
      const passwordError = validatePasswordLength(form.password);
      if (passwordError) validationErrors.password = passwordError;
    }
    if (Object.keys(validationErrors).length) {
      setErrors(validationErrors);
      return;
    }

    const password = form.password;
    const payload: UserRegistrationPayload = {
      email: normalizedEmail,
      password,
      ...(form.name.trim() ? { name: form.name.trim() } : {}),
      ...(form.phone.trim() ? { phone: form.phone.trim() } : {}),
      ...(form.address.trim() ? { address: form.address.trim() } : {}),
    };

    submitting.current = true;
    setLoading(true);
    try {
      if (accountCreated) {
        await authApi.login({ email: normalizedEmail, password });
      } else {
        await registerAndLogin(payload, { email: normalizedEmail, password });
        setAccountCreated(true);
      }
      setForm((current) => ({ ...current, password: '' }));
      await onAuthenticated();
    } catch (caught: unknown) {
      const message = caught instanceof Error ? caught.message : '';
      if (caught instanceof RegistrationSignInError) {
        setAccountCreated(true);
        setForm((current) => ({ ...current, password: '' }));
        setFormError('Your account was created, but sign-in failed. Enter your password and submit to sign in; your account will not be created again.');
      } else if (!accountCreated) {
        if (/HTTP 409|already exists|already registered|duplicate email/i.test(message)) {
          setErrors({ email: 'An account with this email already exists.' });
        } else {
          // authApi formats FastAPI 422 details as "email: ..." or "body → email: ...".
          const fieldErrors = registrationFieldErrors(message);
          if (Object.keys(fieldErrors).length) {
            setErrors(fieldErrors);
            setFormError('Please check the highlighted fields and try again.');
          } else {
            setFormError(registrationErrorMessage(caught));
          }
        }
      } else {
        setForm((current) => ({ ...current, password: '' }));
        setFormError('Your account was created, but sign-in failed. Enter your password and submit to sign in; your account will not be created again.');
      }
    } finally {
      submitting.current = false;
      setLoading(false);
    }
  }

  function fieldError(field: RegistrationField) {
    return errors[field] ? <small className="auth-field-error" id={`register-${field}-error`}>{errors[field]}</small> : null;
  }

  return (
    <section className="auth-panel" aria-labelledby="register-heading">
      <header className="auth-heading">
        <span className="section-kicker">NEW ACCOUNT</span>
        <h1 id="register-heading">Create your Brasaland account</h1>
        <p>Set up your login and add any profile details you want to share.</p>
      </header>
      <form className="auth-form" onSubmit={submit} noValidate>
        <label className="form-field" htmlFor="register-email">
          <span>Email <b>*</b></span>
          <input id="register-email" name="email" type="email" autoComplete="email" required value={form.email}
            aria-invalid={Boolean(errors.email)} aria-describedby={errors.email ? 'register-email-error' : undefined}
            onChange={(event) => change('email', event.target.value)} />
          {fieldError('email')}
        </label>
        <label className="form-field" htmlFor="register-password">
          <span>Password <b>*</b></span>
          <input id="register-password" name="password" type="password" autoComplete="new-password" required value={form.password}
            aria-invalid={Boolean(errors.password)} aria-describedby={errors.password ? 'register-password-error' : undefined}
            onChange={(event) => change('password', event.target.value)} />
          {fieldError('password')}
        </label>
        <label className="form-field" htmlFor="register-name"><span>Name <em>Optional</em></span>
          <input id="register-name" name="name" type="text" autoComplete="name" value={form.name} aria-invalid={Boolean(errors.name)} aria-describedby={errors.name ? 'register-name-error' : undefined} onChange={(event) => change('name', event.target.value)} />{fieldError('name')}
        </label>
        <label className="form-field" htmlFor="register-phone"><span>Phone <em>Optional</em></span>
          <input id="register-phone" name="phone" type="tel" autoComplete="tel" value={form.phone} aria-invalid={Boolean(errors.phone)} aria-describedby={errors.phone ? 'register-phone-error' : undefined} onChange={(event) => change('phone', event.target.value)} />{fieldError('phone')}
        </label>
        <label className="form-field auth-address" htmlFor="register-address"><span>Address <em>Optional</em></span>
          <input id="register-address" name="address" type="text" autoComplete="street-address" value={form.address} aria-invalid={Boolean(errors.address)} aria-describedby={errors.address ? 'register-address-error' : undefined} onChange={(event) => change('address', event.target.value)} />{fieldError('address')}
        </label>
        {formError && <div className="form-error" role="alert"><span aria-hidden="true">!</span>{formError}</div>}
        <button className="button button-primary auth-submit" type="submit" disabled={loading}>
          {loading ? <><span className="button-spinner" aria-hidden="true" /> {accountCreated ? 'Signing in…' : 'Creating account…'}</> : accountCreated ? 'Sign in' : 'Create account'}
        </button>
      </form>
    </section>
  );
}

export default RegisterForm;