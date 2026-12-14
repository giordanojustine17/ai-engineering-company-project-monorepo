import { authenticatedFetch, setAccessToken } from './auth';
import type { Profile, ProfileUpdatePayload, User, UserRegistrationPayload } from './authTypes';

const API_BASE = '/api';

export interface LoginPayload {
  email: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
}

/** HTTP error from the authentication API, retaining status for session decisions. */
export class AuthApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = 'AuthApiError';
  }
}

type ResponseValidator<T> = (value: unknown) => value is T;

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0;
}

function isProfile(value: unknown): value is Profile {
  return isRecord(value)
    && isNonEmptyString(value.id)
    && isNonEmptyString(value.user_id)
    && (value.name === null || typeof value.name === 'string')
    && (value.phone === null || typeof value.phone === 'string')
    && (value.address === null || typeof value.address === 'string');
}

function isUser(value: unknown): value is User {
  return isRecord(value)
    && isNonEmptyString(value.id)
    && isNonEmptyString(value.email)
    && typeof value.is_active === 'boolean'
    && (value.role === 'admin' || value.role === 'manager' || value.role === 'user')
    && isNonEmptyString(value.created_at)
    && Number.isFinite(Date.parse(value.created_at))
    && (!('profile' in value) || value.profile === null || isProfile(value.profile));
}

function isLoginResponse(value: unknown): value is LoginResponse {
  return isRecord(value)
    && isNonEmptyString(value.access_token)
    && typeof value.token_type === 'string'
    && value.token_type.toLowerCase() === 'bearer';
}

function isMessageResponse(value: unknown): value is { message: string } {
  return isRecord(value) && isNonEmptyString(value.message);
}

async function readJsonBody(response: Response, errorMessage: string): Promise<unknown> {
  let text: string;
  try {
    text = await response.text();
  } catch {
    throw new AuthApiError(errorMessage, response.status);
  }
  if (!text.trim()) throw new AuthApiError(errorMessage, response.status);
  try {
    return JSON.parse(text) as unknown;
  } catch {
    throw new AuthApiError(errorMessage, response.status);
  }
}

async function readErrorBody(response: Response): Promise<unknown> {
  try {
    const text = await response.text();
    return text.trim() ? JSON.parse(text) as unknown : null;
  } catch {
    return null;
  }
}

async function readResponse<T>(response: Response, validate: ResponseValidator<T>, responseName: string): Promise<T> {
  if (!response.ok) {
    const body = await readErrorBody(response);
    throw new AuthApiError(readApiError(body, response.status), response.status);
  }
  const value = await readJsonBody(response, `The ${responseName} service returned an invalid response. Check your connection and try again.`);
  if (!validate(value)) {
    throw new AuthApiError(`The ${responseName} service returned unexpected data. Refresh and try again.`, response.status);
  }
  return value;
}

function readApiError(body: unknown, status: number): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === 'string') {
      if (/^incorrect email or password$/i.test(detail.trim())) return 'Incorrect email or password';
      if (/^a user with this email already exists$/i.test(detail.trim())) return 'A user with this email already exists';
      if (/^invalid or expired password reset token\.?$/i.test(detail.trim())) return 'Invalid or expired password reset token.';
      if (/^current password is incorrect\.?$/i.test(detail.trim())) return 'Current password is incorrect.';
      if (/^could not validate credentials$/i.test(detail.trim())) return 'Could not validate credentials';
      if (/^not authorized$/i.test(detail.trim())) return 'Not authorized';
      const fieldMatch = detail.match(/^(?:body\s*→\s*)?(email|password|name|phone|address):/i);
      if (fieldMatch) return `${fieldMatch[1].toLowerCase()}: Check this field and try again.`;
    }
    if (Array.isArray(detail)) {
      const allowed = new Set(['email', 'password', 'name', 'phone', 'address']);
      const fields = [...new Set(detail.flatMap((item) => {
        if (!item || typeof item !== 'object' || !('loc' in item)) return [];
        const loc = (item as { loc: unknown }).loc;
        if (!Array.isArray(loc)) return [];
        const field = String(loc[loc.length - 1] ?? '').toLowerCase();
        return allowed.has(field) ? [field] : [];
      }))];
      if (fields.length) return fields.map((field) => `${field}: Check this field and try again`).join('. ');
    }
  }
  if (status === 401) return 'Your email or password could not be verified. Check your details and try again.';
  if (status === 403) return 'You are not authorized to complete this action. Sign in again or contact your administrator.';
  if (status === 404) return 'The requested account information could not be found. Refresh and try again.';
  if (status === 409) return 'An account with this email already exists.';
  if (status >= 500) return 'The authentication service is temporarily unavailable. Please try again later.';
  return 'The request could not be completed. Review your details and try again.';
}

async function request<T>(
  path: string,
  validate: ResponseValidator<T>,
  responseName: string,
  options: RequestInit = {},
  authenticated = false,
): Promise<T> {
  let response: Response;
  try {
    const fetcher = authenticated ? authenticatedFetch : fetch;
    response = await fetcher(`${API_BASE}${path}`, {
      ...options,
      headers: {
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...options.headers,
      },
    });
  } catch {
    throw new Error('Could not reach the authentication API. Check that the backend is running.');
  }
  return readResponse(response, validate, responseName);
}

export const authApi = {
  /** Log in with the backend's JSON email/password format and save its JWT. */
  async login(credentials: LoginPayload): Promise<LoginResponse> {
    const result = await request('/auth/login', isLoginResponse, 'authentication', {
      method: 'POST',
      body: JSON.stringify(credentials),
    });
    setAccessToken(result.access_token);
    return result;
  },

  /** Register a standard user with optional profile details. */
  register(payload: UserRegistrationPayload): Promise<User> {
    return request('/users', isUser, 'account', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  /** Fetch the signed-in user and linked profile. */
  getCurrentUser(): Promise<User> {
    return request('/auth/me', isUser, 'account', {}, true);
  },

  /** Partially update the signed-in user's profile fields. */
  updateCurrentProfile(payload: ProfileUpdatePayload): Promise<Profile> {
    return request('/profiles/me', isProfile, 'profile', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }, true);
  },

  /** Request a password-reset email without using the authenticated session. */
  forgotPassword(email: string): Promise<{ message: string }> {
    return request('/auth/forgot-password', isMessageResponse, 'password recovery', {
      method: 'POST',
      body: JSON.stringify({ email }),
    });
  },

  /** Reset a password with a one-time token; this public request uses plain fetch. */
  resetPassword(token: string, newPassword: string): Promise<{ message: string }> {
    return request('/auth/reset-password', isMessageResponse, 'password reset', {
      method: 'POST',
      body: JSON.stringify({ token, new_password: newPassword }),
    });
  },

  /** Change the signed-in user's password with the active session. */
  changePassword(currentPassword: string, newPassword: string): Promise<{ message: string }> {
    return request('/auth/change-password', isMessageResponse, 'password change', {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }, true);
  },
};
