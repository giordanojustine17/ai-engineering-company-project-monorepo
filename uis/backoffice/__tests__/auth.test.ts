import {
  authenticatedFetch,
  clearAccessToken,
  getAccessToken,
  onAuthUnauthorized,
  setAccessToken,
} from '../src/auth';

const TOKEN_KEY = 'brasaland_access_token';

describe('access-token storage', () => {
  beforeEach(() => window.localStorage.clear());

  test('stores, reads, and removes the access token', () => {
    // Arrange / Act
    setAccessToken('jwt-one');

    // Assert
    expect(getAccessToken()).toBe('jwt-one');
    expect(window.localStorage.getItem(TOKEN_KEY)).toBe('jwt-one');

    // Act / Assert
    clearAccessToken();
    expect(getAccessToken()).toBeNull();
  });

  test('falls back safely when browser storage throws', () => {
    // Arrange
    const getItem = jest.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('storage denied');
    });
    const setItem = jest.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('storage denied');
    });
    const removeItem = jest.spyOn(Storage.prototype, 'removeItem').mockImplementation(() => {
      throw new Error('storage denied');
    });

    // Act / Assert
    expect(() => setAccessToken('jwt')).not.toThrow();
    expect(getAccessToken()).toBeNull();
    expect(() => clearAccessToken()).not.toThrow();

    getItem.mockRestore();
    setItem.mockRestore();
    removeItem.mockRestore();
  });
});

describe('authenticatedFetch', () => {
  const originalFetch = globalThis.fetch;
  const handlers = new Set<() => void>();

  beforeEach(() => {
    window.localStorage.clear();
    globalThis.fetch = jest.fn();
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
    handlers.forEach((unsubscribe) => unsubscribe());
    handlers.clear();
  });

  test('attaches the saved bearer token to same-origin requests', async () => {
    // Arrange
    setAccessToken('jwt-protected');
    (globalThis.fetch as jest.Mock).mockResolvedValue(new Response('ok', { status: 200 }));

    // Act
    await authenticatedFetch('/api/private');

    // Assert
    const [, init] = (globalThis.fetch as jest.Mock).mock.calls[0] as [RequestInfo, RequestInit];
    expect(new Headers(init.headers).get('Authorization')).toBe('Bearer jwt-protected');
    expect(init.cache).toBe('no-store');
  });

  test('does not send a stored bearer token to an external origin', async () => {
    // Arrange
    setAccessToken('jwt-private');
    (globalThis.fetch as jest.Mock).mockResolvedValue(new Response('ok', { status: 200 }));

    // Act
    await authenticatedFetch('https://outside.example/resource', {
      headers: { Authorization: 'Bearer caller-token' },
    });

    // Assert
    const [, init] = (globalThis.fetch as jest.Mock).mock.calls[0] as [RequestInfo, RequestInit];
    expect(new Headers(init.headers).has('Authorization')).toBe(false);
  });

  test('clears token and notifies handlers for a same-origin 401', async () => {
    // Arrange
    setAccessToken('expired-jwt');
    const onUnauthorized = jest.fn();
    const unsubscribe = onAuthUnauthorized(onUnauthorized);
    handlers.add(unsubscribe);
    (globalThis.fetch as jest.Mock).mockResolvedValue(new Response('', { status: 401 }));

    // Act
    const response = await authenticatedFetch('/api/private');

    // Assert
    expect(response.status).toBe(401);
    expect(getAccessToken()).toBeNull();
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });

  test('does not invalidate a session for an external 401 and propagates network failures', async () => {
    // Arrange
    setAccessToken('valid-local-token');
    const onUnauthorized = jest.fn();
    const unsubscribe = onAuthUnauthorized(onUnauthorized);
    handlers.add(unsubscribe);
    (globalThis.fetch as jest.Mock)
      .mockResolvedValueOnce(new Response('', { status: 401 }))
      .mockRejectedValueOnce(new TypeError('network down'));

    // Act / Assert
    await authenticatedFetch('https://outside.example/private');
    expect(getAccessToken()).toBe('valid-local-token');
    expect(onUnauthorized).not.toHaveBeenCalled();
    await expect(authenticatedFetch('/api/private')).rejects.toThrow('network down');
  });

  test('unsubscribe stops future unauthorized notifications', async () => {
    // Arrange
    setAccessToken('jwt');
    const handler = jest.fn();
    const unsubscribe = onAuthUnauthorized(handler);
    unsubscribe();
    (globalThis.fetch as jest.Mock).mockResolvedValue(new Response('', { status: 401 }));

    // Act
    await authenticatedFetch('/api/private');

    // Assert
    expect(handler).not.toHaveBeenCalled();
  });

  test('a throwing unauthorized callback does not replace the 401 response', async () => {
    // Arrange
    setAccessToken('expired');
    const unsubscribe = onAuthUnauthorized(() => { throw new Error('redirect failed'); });
    (globalThis.fetch as jest.Mock).mockResolvedValue(new Response('', { status: 401 }));

    // Act / Assert
    await expect(authenticatedFetch('/api/private')).resolves.toMatchObject({ status: 401 });
    expect(getAccessToken()).toBeNull();
    unsubscribe();
  });
});