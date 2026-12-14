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

async function readResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    throw new AuthApiError(readApiError(body, response.status), response.status);
  }
  return response.json() as Promise<T>;
}

function readApiError(body: unknown, status: number): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((item) => {
          if (item && typeof item === 'object' && 'msg' in item) {
            const message = String((item as { msg: unknown }).msg);
            const location = 'loc' in item
              ? String((item as { loc: unknown[] }).loc.slice(1).join(' → '))
              : '';
            return location ? `${location}: ${message}` : message;
          }
          return String(item);
        })
        .join('. ');
    }
  }
  return `The request failed (HTTP ${status}). Please try again.`;
}

async function request<T>(path: string, options: RequestInit = {}, authenticated = false): Promise<T> {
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
  return readResponse<T>(response);
}

export const authApi = {
  /** Log in with the backend's JSON email/password format and save its JWT. */
  async login(credentials: LoginPayload): Promise<LoginResponse> {
    const result = await request<LoginResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(credentials),
    });
    setAccessToken(result.access_token);
    return result;
  },

  /** Register a standard user with optional profile details. */
  register(payload: UserRegistrationPayload): Promise<User> {
    return request<User>('/users', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  /** Fetch the signed-in user and linked profile. */
  getCurrentUser(): Promise<User> {
    return request<User>('/auth/me', {}, true);
  },

  /** Partially update the signed-in user's profile fields. */
  updateCurrentProfile(payload: ProfileUpdatePayload): Promise<Profile> {
    return request<Profile>('/profiles/me', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }, true);
  },

  /** Request a password-reset email without using the authenticated session. */
  forgotPassword(email: string): Promise<{ message: string }> {
    return request<{ message: string }>('/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify({ email }),
    });
  },

  /** Reset a password with a one-time token; this public request uses plain fetch. */
  resetPassword(token: string, newPassword: string): Promise<{ message: string }> {
    return request<{ message: string }>('/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({ token, new_password: newPassword }),
    });
  },

  /** Change the signed-in user's password with the active session. */
  changePassword(currentPassword: string, newPassword: string): Promise<{ message: string }> {
    return request<{ message: string }>('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }, true);
  },
};
