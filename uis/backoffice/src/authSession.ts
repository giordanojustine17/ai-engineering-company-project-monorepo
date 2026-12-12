import { authApi, AuthApiError } from './authApi';
import { clearAccessToken, getAccessToken, onAuthUnauthorized } from './auth';
import type { User } from './authTypes';

export type AuthStatus = 'loading' | 'authenticated' | 'unauthenticated' | 'error';

export interface AuthSessionSnapshot {
  status: AuthStatus;
  user: User | null;
  error: Error | null;
  loading: boolean;
  isAuthenticated: boolean;
}

export interface AuthSessionDependencies {
  getAccessToken: () => string | null;
  clearAccessToken: () => void;
  onAuthUnauthorized: (handler: () => void) => () => void;
  getCurrentUser: () => Promise<User>;
}

const defaultDependencies: AuthSessionDependencies = {
  getAccessToken,
  clearAccessToken,
  onAuthUnauthorized,
  getCurrentUser: () => authApi.getCurrentUser(),
};

/** Framework-independent session state machine, also used by the React context. */
export class AuthSessionManager {
  private snapshot: AuthSessionSnapshot = {
    status: 'loading', user: null, error: null, loading: true, isAuthenticated: false,
  };
  private listeners = new Set<() => void>();
  private unsubscribeUnauthorized: (() => void) | null = null;
  private validation: Promise<User | null> | null = null;
  private initialization: Promise<User | null> | null = null;
  private requestVersion = 0;

  constructor(private readonly dependencies: AuthSessionDependencies = defaultDependencies) {}

  getSnapshot = (): AuthSessionSnapshot => this.snapshot;

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  private update(status: AuthStatus, user: User | null = null, error: Error | null = null): void {
    this.snapshot = {
      status,
      user,
      error,
      loading: status === 'loading',
      isAuthenticated: status === 'authenticated' && user !== null,
    };
    for (const listener of this.listeners) listener();
  }

  /** Subscribe to protected-request 401s; calling start again safely resubscribes. */
  start(): void {
    if (!this.unsubscribeUnauthorized) {
      this.unsubscribeUnauthorized = this.dependencies.onAuthUnauthorized(() => this.invalidateSession());
    }
    if (!this.initialization) {
      this.initialization = this.dependencies.getAccessToken()
        ? this.refreshUser()
        : Promise.resolve(null).then(() => {
          this.update('unauthenticated');
          return null;
        });
    }
  }

  stop(): void {
    this.unsubscribeUnauthorized?.();
    this.unsubscribeUnauthorized = null;
  }

  /** Revalidate the saved JWT and refresh user details. Concurrent calls share one request. */
  refreshUser(): Promise<User | null> {
    if (this.validation) return this.validation;
    if (!this.dependencies.getAccessToken()) {
      this.update('unauthenticated');
      return Promise.resolve(null);
    }

    const version = ++this.requestVersion;
    this.update('loading');
    const request = this.dependencies.getCurrentUser()
      .then((user) => {
        if (version === this.requestVersion) this.update('authenticated', user);
        return version === this.requestVersion ? user : null;
      })
      .catch((caught: unknown) => {
        if (version !== this.requestVersion) return null;
        const error = caught instanceof Error ? caught : new Error('Unable to validate your session.');
        if (error instanceof AuthApiError && error.status === 401) {
          this.dependencies.clearAccessToken();
          this.update('unauthenticated');
        } else {
          // Keep the token for retry: network errors and server outages do not prove it invalid.
          this.update('error', null, error);
        }
        return null;
      })
      .finally(() => {
        if (this.validation === request) this.validation = null;
      });
    this.validation = request;
    return request;
  }

  /** Clear local credentials and authenticated user state immediately. */
  logout(): void {
    this.invalidateSession();
  }

  /** Replace the authenticated user after an account-profile update. */
  updateUser(user: User): void {
    if (this.snapshot.status === 'authenticated') this.update('authenticated', user);
  }

  private invalidateSession(): void {
    this.requestVersion += 1;
    this.dependencies.clearAccessToken();
    this.update('unauthenticated');
  }
}
