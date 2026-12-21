import { authApi, AuthApiError } from '../src/authApi';
import { getAccessToken } from '../src/auth';

const user = {
  id: 'user-1',
  email: 'buyer@example.com',
  is_active: true,
  role: 'user',
  created_at: '2026-01-02T03:04:05Z',
};
const profile = { id: 'profile-1', user_id: 'user-1', name: null, phone: null, address: null };
const originalFetch = globalThis.fetch;

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

describe('authApi', () => {
  beforeEach(() => {
    window.localStorage.clear();
    globalThis.fetch = jest.fn();
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  test('login posts the contract and stores a valid bearer token', async () => {
    // Arrange
    (globalThis.fetch as jest.Mock).mockResolvedValue(jsonResponse({ access_token: 'jwt', token_type: 'Bearer' }));

    // Act
    const result = await authApi.login({ email: 'buyer@example.com', password: 'secret' });

    // Assert
    expect(result.access_token).toBe('jwt');
    expect(getAccessToken()).toBe('jwt');
    expect((globalThis.fetch as jest.Mock).mock.calls[0]).toEqual([
      '/api/auth/login',
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ email: 'buyer@example.com', password: 'secret' }) }),
    ]);
  });

  test.each([
    ['register', () => authApi.register({ email: user.email, password: 'secret' }), '/api/users', user],
    ['getCurrentUser', () => authApi.getCurrentUser(), '/api/auth/me', user],
    ['updateCurrentProfile', () => authApi.updateCurrentProfile({ name: 'Buyer' }), '/api/profiles/me', { ...profile, name: 'Buyer' }],
    ['forgotPassword', () => authApi.forgotPassword(user.email), '/api/auth/forgot-password', { message: 'If that address is registered, you will receive a link.' }],
    ['resetPassword', () => authApi.resetPassword('reset-token', 'new-secret'), '/api/auth/reset-password', { message: 'Password updated.' }],
    ['changePassword', () => authApi.changePassword('old-secret', 'new-secret'), '/api/auth/change-password', { message: 'Password updated.' }],
  ])('%s accepts a valid response from its endpoint', async (_name, call, path, body) => {
    // Arrange
    (globalThis.fetch as jest.Mock).mockResolvedValue(jsonResponse(body));

    // Act
    await expect(call()).resolves.toEqual(body);

    // Assert
    expect((globalThis.fetch as jest.Mock).mock.calls[0]?.[0]).toBe(path);
  });

  test('authenticated methods use authenticatedFetch and send JSON payloads', async () => {
    // Arrange
    (globalThis.fetch as jest.Mock).mockResolvedValue(jsonResponse(user));

    // Act
    await authApi.getCurrentUser();

    // Assert
    expect((globalThis.fetch as jest.Mock).mock.calls[0]?.[0]).toBe('/api/auth/me');
    expect((globalThis.fetch as jest.Mock).mock.calls[0]?.[1]).toEqual(expect.objectContaining({ cache: 'no-store' }));
  });

  test.each([
    ['register', () => authApi.register({ email: user.email, password: 'secret' }), { ...user, role: 'owner' }],
    ['getCurrentUser', () => authApi.getCurrentUser(), { ...user, is_active: 'yes' }],
    ['updateCurrentProfile', () => authApi.updateCurrentProfile({ name: 'Buyer' }), { ...profile, user_id: '' }],
    ['forgotPassword', () => authApi.forgotPassword(user.email), { message: '' }],
    ['resetPassword', () => authApi.resetPassword('token', 'new-secret'), null],
    ['changePassword', () => authApi.changePassword('old-secret', 'new-secret'), { message: 7 }],
  ])('%s rejects malformed successful response data safely', async (_name, call, invalid) => {
    // Arrange
    (globalThis.fetch as jest.Mock).mockResolvedValue(jsonResponse(invalid));

    // Act / Assert
    await expect(call()).rejects.toThrow(/unexpected data/i);
  });

  test('maps HTTP errors safely and retains their status', async () => {
    // Arrange
    (globalThis.fetch as jest.Mock).mockResolvedValue(jsonResponse({ detail: 'database password secret' }, 500));

    // Act
    const request = authApi.getCurrentUser();

    // Assert
    await expect(request).rejects.toBeInstanceOf(AuthApiError);
    await expect(request).rejects.toMatchObject({
      status: 500,
      message: 'The authentication service is temporarily unavailable. Please try again later.',
    });
  });

  test('uses a safe network error and rejects invalid or empty JSON responses', async () => {
    // Arrange / Act / Assert
    (globalThis.fetch as jest.Mock).mockRejectedValueOnce(new TypeError('socket details'));
    await expect(authApi.forgotPassword(user.email)).rejects.toThrow(/backend is running/i);

    (globalThis.fetch as jest.Mock).mockResolvedValueOnce(new Response('{bad json', { status: 200 }));
    await expect(authApi.login({ email: user.email, password: 'secret' })).rejects.toThrow(/invalid response/i);

    (globalThis.fetch as jest.Mock).mockResolvedValueOnce(new Response('', { status: 200 }));
    await expect(authApi.forgotPassword(user.email)).rejects.toThrow(/invalid response/i);
  });

  test('rejects an invalid login response without storing a token', async () => {
    // Arrange
    (globalThis.fetch as jest.Mock).mockResolvedValue(jsonResponse({ access_token: '', token_type: 'Bearer' }));

    // Act / Assert
    await expect(authApi.login({ email: user.email, password: 'secret' })).rejects.toThrow(/unexpected data/i);
    expect(getAccessToken()).toBeNull();
  });
});