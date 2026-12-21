import { AuthApiError } from '../src/authApi';
import { AuthSessionManager, type AuthSessionDependencies } from '../src/authSession';
import type { User } from '../src/authTypes';

const user: User = {
  id: 'user-1', email: 'buyer@example.com', is_active: true, role: 'user', created_at: '2026-01-02T03:04:05Z',
};

function makeDependencies(overrides: Partial<AuthSessionDependencies> = {}) {
  const dependencies: AuthSessionDependencies = {
    getAccessToken: jest.fn(() => 'jwt'),
    clearAccessToken: jest.fn(),
    onAuthUnauthorized: jest.fn(() => jest.fn()),
    getCurrentUser: jest.fn(async () => user),
    ...overrides,
  };
  return dependencies;
}

describe('AuthSessionManager', () => {
  test('validates a saved token and publishes authenticated user state', async () => {
    // Arrange
    const dependencies = makeDependencies();
    const manager = new AuthSessionManager(dependencies);
    const listener = jest.fn();
    manager.subscribe(listener);

    // Act
    manager.start();
    await manager.refreshUser();

    // Assert
    expect(manager.getSnapshot()).toMatchObject({ status: 'authenticated', user, loading: false, isAuthenticated: true });
    expect(dependencies.getCurrentUser).toHaveBeenCalledTimes(1);
    expect(listener).toHaveBeenCalled();
  });

  test('unsubscribe removes a listener from subsequent state updates', async () => {
    const manager = new AuthSessionManager(makeDependencies());
    const listener = jest.fn();
    const unsubscribe = manager.subscribe(listener);

    await manager.refreshUser();
    const callsBeforeUnsubscribe = listener.mock.calls.length;

    unsubscribe();
    manager.updateUser({ ...user, email: 'after-unsubscribe@example.com' });

    expect(listener).toHaveBeenCalledTimes(callsBeforeUnsubscribe);
    expect(manager.getSnapshot().user?.email).toBe('after-unsubscribe@example.com');
  });

  test('repeated start does not duplicate unauthorized subscriptions or validation', async () => {
    const dependencies = makeDependencies();
    const manager = new AuthSessionManager(dependencies);

    manager.start();
    manager.start();
    await manager.refreshUser();

    expect(dependencies.onAuthUnauthorized).toHaveBeenCalledTimes(1);
    expect(dependencies.getCurrentUser).toHaveBeenCalledTimes(1);

    manager.stop();
  });

  test('shares concurrent validation requests', async () => {
    // Arrange
    let resolveUser!: (value: User) => void;
    const getCurrentUser = jest.fn(() => new Promise<User>((resolve) => { resolveUser = resolve; }));
    const manager = new AuthSessionManager(makeDependencies({ getCurrentUser }));
    const first = manager.refreshUser();
    const second = manager.refreshUser();

    // Act
    resolveUser(user);
    await Promise.all([first, second]);

    // Assert
    expect(getCurrentUser).toHaveBeenCalledTimes(1);
    expect(manager.getSnapshot().user).toEqual(user);
  });

  test('clears an invalid 401 session but preserves credentials on temporary failure', async () => {
    // Arrange
    const clearAccessToken = jest.fn();
    const invalid = new AuthSessionManager(makeDependencies({
      clearAccessToken,
      getCurrentUser: jest.fn().mockRejectedValue(new AuthApiError('Not authorized', 401)),
    }));
    const temporary = new AuthSessionManager(makeDependencies({
      clearAccessToken,
      getCurrentUser: jest.fn().mockRejectedValue(new Error('offline')),
    }));

    // Act
    await invalid.refreshUser();
    await temporary.refreshUser();

    // Assert
    expect(invalid.getSnapshot().status).toBe('unauthenticated');
    expect(temporary.getSnapshot()).toMatchObject({ status: 'error', error: new Error('offline') });
    expect(clearAccessToken).toHaveBeenCalledTimes(1);
  });

  test('handles missing credentials, logout cleanup, subscription stop, and user replacement', async () => {
    // Arrange
    const unsubscribe = jest.fn();
    const dependencies = makeDependencies({
      getAccessToken: jest.fn(() => null),
      onAuthUnauthorized: jest.fn(() => unsubscribe),
    });
    const manager = new AuthSessionManager(dependencies);
    manager.start();
    await Promise.resolve();

    // Act
    expect(manager.getSnapshot().status).toBe('unauthenticated');
    manager.updateUser(user);
    expect(manager.getSnapshot().user).toBeNull();
    manager.stop();
    expect(unsubscribe).toHaveBeenCalledTimes(1);
    manager.logout();
    expect(dependencies.clearAccessToken).toHaveBeenCalledTimes(1);
    expect(manager.getSnapshot().user).toBeNull();

    const authenticated = new AuthSessionManager(makeDependencies());
    await authenticated.refreshUser();
    const replacement = { ...user, email: 'updated@example.com' };
    authenticated.updateUser(replacement);

    // Assert
    expect(authenticated.getSnapshot().user).toEqual(replacement);
  });
});