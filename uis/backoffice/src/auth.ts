const ACCESS_TOKEN_KEY = 'brasaland_access_token';

type UnauthorizedHandler = () => void;
const unauthorizedHandlers = new Set<UnauthorizedHandler>();

/** Store the JWT in localStorage when running in a browser. */
export function setAccessToken(token: string): void {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(ACCESS_TOKEN_KEY, token);
  } catch {
    // Storage can be unavailable in restricted browser contexts or during SSR.
  }
}

/** Read the JWT, or return null when it is unavailable (including during SSR). */
export function getAccessToken(): string | null {
  if (typeof window === 'undefined') return null;
  try {
    return window.localStorage.getItem(ACCESS_TOKEN_KEY);
  } catch {
    return null;
  }
}

/** Remove the saved JWT without ever storing or touching password values. */
export function clearAccessToken(): void {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.removeItem(ACCESS_TOKEN_KEY);
  } catch {
    // Clearing storage must not crash the application if storage is unavailable.
  }
}

/**
 * Subscribe to protected-request 401 responses. Applications can register a
 * callback that redirects to /login; calling the returned function unsubscribes.
 */
export function onAuthUnauthorized(handler: UnauthorizedHandler): () => void {
  unauthorizedHandlers.add(handler);
  return () => unauthorizedHandlers.delete(handler);
}

function notifyUnauthorized(): void {
  for (const handler of unauthorizedHandlers) {
    try {
      handler();
    } catch {
      // A redirect callback should not replace the API's normal error handling.
    }
  }
}

/** Only application-origin requests are trusted to receive or invalidate a session. */
function isSameOriginRequest(input: RequestInfo | URL): boolean {
  if (typeof window === 'undefined') return false;
  try {
    const requestUrl = typeof input === 'string'
      ? input
      : input instanceof URL
        ? input.href
        : input.url;
    return new URL(requestUrl, window.location.origin).origin === window.location.origin;
  } catch {
    return false;
  }
}

/** Fetch a protected endpoint with the saved bearer token and handle 401s. */
export async function authenticatedFetch(
  input: RequestInfo | URL,
  init: RequestInit = {},
): Promise<Response> {
  const requestHeaders = typeof Request !== 'undefined' && input instanceof Request
    ? input.headers
    : undefined;
  const headers = new Headers(requestHeaders);
  new Headers(init.headers).forEach((value, name) => headers.set(name, value));
  const trustedRequest = isSameOriginRequest(input);
  const token = trustedRequest ? getAccessToken() : null;
  if (token) headers.set('Authorization', `Bearer ${token}`);
  else headers.delete('Authorization');

  // Protected GETs must not be satisfied from the browser's HTTP cache: the
  // bearer token can change in localStorage without changing the request URL.
  const response = await fetch(input, { ...init, headers, cache: 'no-store' });
  if (trustedRequest && response.status === 401) {
    clearAccessToken();
    notifyUnauthorized();
  }
  return response;
}
