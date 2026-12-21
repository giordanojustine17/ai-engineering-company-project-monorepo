import type { User } from '../authTypes';
import { AuthApiError } from '../authApi';

export class AuthenticationCompletionError extends Error {
  constructor(readonly kind: 'session' | 'temporary') {
    super(kind === 'session'
      ? 'Your session could not be verified. Please sign in again.'
      : 'Sign-in succeeded, but your session could not be verified. Check your connection and try again.');
    this.name = 'AuthenticationCompletionError';
  }
}

function isVerifiedUser(value: unknown): value is User {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  const user = value as Record<string, unknown>;
  if (typeof user.id !== 'string' || !user.id.trim()
    || typeof user.email !== 'string' || !user.email.trim()
    || typeof user.is_active !== 'boolean'
    || !['admin', 'manager', 'user'].includes(String(user.role))
    || typeof user.created_at !== 'string' || !user.created_at.trim()) return false;
  if (user.profile === undefined || user.profile === null) return true;
  if (typeof user.profile !== 'object' || Array.isArray(user.profile)) return false;
  const profile = user.profile as Record<string, unknown>;
  return typeof profile.id === 'string' && typeof profile.user_id === 'string'
    && (profile.name === null || typeof profile.name === 'string')
    && (profile.phone === null || typeof profile.phone === 'string')
    && (profile.address === null || typeof profile.address === 'string');
}

/** Redirect only after the saved token has been validated and a user is available. */
export async function completeAuthentication(
  refreshUser: () => Promise<User | null>,
  navigateToDashboard: () => void,
): Promise<boolean> {
  let user: User | null;
  try {
    user = await refreshUser();
  } catch (error: unknown) {
    if (error instanceof AuthApiError && error.status === 401) {
      throw new AuthenticationCompletionError('session');
    }
    throw new AuthenticationCompletionError('temporary');
  }
  if (!isVerifiedUser(user)) throw new AuthenticationCompletionError('session');
  navigateToDashboard();
  return true;
}

/** Run completion with predictable UI state cleanup and safe feedback. */
export async function completeAuthenticationWithFeedback(
  refreshUser: () => Promise<User | null>,
  navigateToDashboard: () => void,
  setLoading: (loading: boolean) => void,
  setMessage: (message: string) => void,
  setSuccess: (success: boolean) => void,
): Promise<void> {
  setLoading(true);
  setMessage('');
  setSuccess(false);
  try {
    await completeAuthentication(refreshUser, () => {
      setSuccess(true);
      navigateToDashboard();
    });
  } catch (error: unknown) {
    setMessage(error instanceof AuthenticationCompletionError
      ? error.message
      : 'Sign-in could not be completed. Please try again.');
  } finally {
    setLoading(false);
  }
}
