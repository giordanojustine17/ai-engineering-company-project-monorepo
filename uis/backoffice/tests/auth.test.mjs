import assert from 'node:assert/strict';
import { after, before, beforeEach, test } from 'node:test';

let auth;
let authApi;
let authFormActions;
let supplierApi;
let LoginForm;
let loginErrorMessage;
let RegisterForm;
let registrationErrorMessage;
let registrationFieldErrors;
let ForgotPasswordForm;
let validateForgotPasswordEmail;
let ResetPasswordForm;
let validateResetPassword;
let removeResetTokenFromUrl;
let PasswordResetSuccessNotice;
let ChangePasswordForm;
let validateChangePassword;
let passwordPolicy;
let AccountProfile;
let accountProfileActions;
let AuthApiError;
let AuthSessionManager;
let AuthProvider;
let useAuth;
let AuthGuard;
let completeAuthentication;
let completeAuthenticationWithFeedback;
let logoutAndNavigate;
let logoutWithFeedback;
let AuthenticationCompletionError;
let createElement;
let renderToStaticMarkup;
let storage;
let originalFetch;

function installBrowserStorage() {
  storage = new Map();
  globalThis.window = {
    location: { origin: 'http://localhost:5173' },
    localStorage: {
      getItem(key) { return storage.has(key) ? storage.get(key) : null; },
      setItem(key, value) { storage.set(key, String(value)); },
      removeItem(key) { storage.delete(key); },
    },
  };
}

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function textResponse(body, status = 200) {
  return new Response(body, { status, headers: { 'Content-Type': 'application/json' } });
}

const validUser = {
  id: 'user-1', email: 'lucia@example.com', is_active: true, role: 'user',
  created_at: '2026-12-11T00:00:00Z',
};
const validProfile = {
  id: 'profile-1', user_id: 'user-1', name: 'Lucía', phone: null, address: 'Medellín',
};
const validSupplier = {
  id: 7, name: 'Test Foods', country: 'Colombia', categories: ['carne'], rate_per_unit: 1,
  currency: 'COP', updated_at: '2026-12-11T00:00:00Z', status: 'active',
  contact_email: null, notes: null,
};

before(async () => {
  auth = await import('../src/auth.ts');
  authApi = await import('../src/authApi.ts');
  ({ AuthApiError } = authApi);
  ({ AuthSessionManager } = await import('../src/authSession.ts'));
  ({ AuthProvider, useAuth } = await import('../src/authContext.tsx'));
  ({ AuthGuard } = await import('../src/components/AuthGuard.tsx'));
  ({ completeAuthentication } = await import('../src/app/completeAuthentication.ts'));
  ({ AuthenticationCompletionError, completeAuthenticationWithFeedback } = await import('../src/app/completeAuthentication.ts'));
  ({ logoutAndNavigate, logoutWithFeedback } = await import('../src/app/logout.ts'));
  authFormActions = await import('../src/authFormActions.ts');
  ({ LoginForm, loginErrorMessage } = await import('../src/components/LoginForm.tsx'));
  ({ RegisterForm, registrationErrorMessage, registrationFieldErrors } = await import('../src/components/RegisterForm.tsx'));
  ({ ForgotPasswordForm, validateForgotPasswordEmail } = await import('../src/components/ForgotPasswordForm.tsx'));
  ({ ResetPasswordForm, validateResetPassword } = await import('../src/components/ResetPasswordForm.tsx'));
  ({ removeResetTokenFromUrl } = await import('../src/resetPasswordUrl.ts'));
  ({ PasswordResetSuccessNotice } = await import('../src/components/PasswordResetSuccessNotice.tsx'));
  ({ ChangePasswordForm, validateChangePassword } = await import('../src/components/ChangePasswordForm.tsx'));
  passwordPolicy = await import('../src/passwordPolicy.ts');
  ({ AccountProfile } = await import('../src/components/AccountProfile.tsx'));
  accountProfileActions = await import('../src/accountProfileActions.ts');
  ({ createElement } = await import('react'));
  ({ renderToStaticMarkup } = await import('react-dom/server'));
  supplierApi = await import('../src/api.ts');
  originalFetch = globalThis.fetch;
});

beforeEach(() => {
  installBrowserStorage();
  globalThis.fetch = originalFetch;
});

after(async () => {
  globalThis.fetch = originalFetch;
  delete globalThis.window;
});

test('JWT storage saves, reads, and removes the token', () => {
  auth.setAccessToken('jwt-123');
  assert.equal(auth.getAccessToken(), 'jwt-123');
  auth.clearAccessToken();
  assert.equal(auth.getAccessToken(), null);
});

test('authenticatedFetch attaches bearer token and preserves existing headers', async () => {
  auth.setAccessToken('jwt-abc');
  let captured;
  globalThis.fetch = async (input, init) => {
    captured = { input, headers: new Headers(init.headers), cache: init.cache };
    return jsonResponse({ ok: true });
  };

  await auth.authenticatedFetch('/api/private', {
    headers: { 'Content-Type': 'application/json', 'X-Trace': 'trace-1' },
  });

  assert.equal(captured.headers.get('Authorization'), 'Bearer jwt-abc');
  assert.equal(captured.headers.get('Content-Type'), 'application/json');
  assert.equal(captured.headers.get('X-Trace'), 'trace-1');
  assert.equal(captured.cache, 'no-store');
});

test('authenticatedFetch reads a changed token and bypasses cached protected responses', async () => {
  auth.setAccessToken('initial-jwt');
  const requests = [];
  globalThis.fetch = async (_input, init) => {
    requests.push({
      authorization: new Headers(init.headers).get('Authorization'),
      cache: init.cache,
    });
    return jsonResponse({ email: 'lucia@example.com' });
  };

  await auth.authenticatedFetch('/api/auth/me');
  storage.set('brasaland_access_token', 'invalid-test-token');
  await auth.authenticatedFetch('/api/auth/me');

  assert.deepEqual(requests, [
    { authorization: 'Bearer initial-jwt', cache: 'no-store' },
    { authorization: 'Bearer invalid-test-token', cache: 'no-store' },
  ]);
});

test('external URLs never receive saved bearer or explicitly supplied Authorization tokens', async () => {
  auth.setAccessToken('secret-jwt');
  let captured;
  globalThis.fetch = async (_input, init) => {
    captured = new Headers(init.headers);
    return jsonResponse({ ok: true });
  };

  await auth.authenticatedFetch('https://third-party.example/private', {
    headers: { Authorization: 'Bearer caller-secret', 'X-Trace': 'external' },
  });

  assert.equal(captured.has('Authorization'), false);
  assert.equal(captured.get('X-Trace'), 'external');
  assert.equal(auth.getAccessToken(), 'secret-jwt');
});

test('same-origin requests without a stored token discard caller-supplied Authorization', async () => {
  let captured;
  globalThis.fetch = async (_input, init) => {
    captured = new Headers(init.headers);
    return jsonResponse({ ok: true });
  };

  await auth.authenticatedFetch('/api/private', {
    headers: { Authorization: 'Bearer stale-caller-token' },
  });

  assert.equal(captured.has('Authorization'), false);
});

test('same-origin protected 401 clears token and notifies unauthorized handlers', async () => {
  auth.setAccessToken('expired-jwt');
  let notifications = 0;
  const unsubscribe = auth.onAuthUnauthorized(() => { notifications += 1; });
  globalThis.fetch = async () => jsonResponse({ detail: 'Could not validate credentials' }, 401);

  const response = await auth.authenticatedFetch('/api/private');
  unsubscribe();

  assert.equal(response.status, 401);
  assert.equal(auth.getAccessToken(), null);
  assert.equal(notifications, 1);
});

test('protected 401 invalidates the shared auth session and clears its stored JWT', async () => {
  auth.setAccessToken('expired-session-jwt');
  globalThis.fetch = async () => jsonResponse({ detail: 'Could not validate credentials' }, 401);
  const manager = new AuthSessionManager({
    getAccessToken: auth.getAccessToken,
    clearAccessToken: auth.clearAccessToken,
    onAuthUnauthorized: auth.onAuthUnauthorized,
    getCurrentUser: async () => ({ id: 'user-1', email: 'lucia@example.com', is_active: true, role: 'user', created_at: 'now' }),
  });
  manager.start();
  await manager.refreshUser();
  assert.equal(manager.getSnapshot().status, 'authenticated');

  await auth.authenticatedFetch('/api/suppliers');

  assert.equal(auth.getAccessToken(), null);
  assert.equal(manager.getSnapshot().status, 'unauthenticated');
  assert.equal(manager.getSnapshot().isAuthenticated, false);
  manager.stop();
});

test('session manager validates a stored token and shares concurrent refresh requests', async () => {
  let requests = 0;
  const user = { id: 'user-1', email: 'lucia@example.com', is_active: true, role: 'user', created_at: '2026-12-11T00:00:00Z' };
  let resolveUser;
  const manager = new AuthSessionManager({
    getAccessToken: () => 'stored-jwt',
    clearAccessToken() {},
    onAuthUnauthorized: () => () => {},
    getCurrentUser: () => { requests += 1; return new Promise((resolve) => { resolveUser = resolve; }); },
  });

  manager.start();
  assert.equal(manager.getSnapshot().status, 'loading');
  const first = manager.refreshUser();
  const second = manager.refreshUser();
  assert.equal(requests, 1);
  resolveUser(user);
  assert.deepEqual(await first, user);
  assert.deepEqual(await second, user);
  assert.equal(manager.getSnapshot().isAuthenticated, true);
  assert.deepEqual(manager.getSnapshot().user, user);
  manager.stop();
});

test('session manager clears invalid credentials but preserves token on temporary errors', async () => {
  let token = 'bad-jwt';
  let clears = 0;
  const manager = new AuthSessionManager({
    getAccessToken: () => token,
    clearAccessToken() { token = null; clears += 1; },
    onAuthUnauthorized: () => () => {},
    getCurrentUser: async () => { throw new AuthApiError('Invalid credentials', 401); },
  });
  manager.start();
  await manager.refreshUser();
  assert.equal(manager.getSnapshot().status, 'unauthenticated');
  assert.equal(token, null);
  assert.equal(clears, 1);
  manager.stop();

  token = 'maybe-valid-jwt';
  const temporaryFailure = new Error('Could not reach the authentication API.');
  const retryable = new AuthSessionManager({
    getAccessToken: () => token,
    clearAccessToken() { token = null; },
    onAuthUnauthorized: () => () => {},
    getCurrentUser: async () => { throw temporaryFailure; },
  });
  await retryable.refreshUser();
  assert.equal(retryable.getSnapshot().status, 'error');
  assert.equal(retryable.getSnapshot().error, temporaryFailure);
  assert.equal(token, 'maybe-valid-jwt');
});

test('session manager clears user on logout and removes its unauthorized subscription', async () => {
  let token = 'session-jwt';
  let unauthorized;
  let unsubscribed = 0;
  const user = { id: 'user-1', email: 'lucia@example.com', is_active: true, role: 'user', created_at: '2026-12-11T00:00:00Z' };
  const manager = new AuthSessionManager({
    getAccessToken: () => token,
    clearAccessToken() { token = null; },
    onAuthUnauthorized(handler) { unauthorized = handler; return () => { unsubscribed += 1; }; },
    getCurrentUser: async () => user,
  });
  manager.start();
  await manager.refreshUser();
  assert.equal(manager.getSnapshot().user, user);
  manager.logout();
  assert.equal(manager.getSnapshot().status, 'unauthenticated');
  assert.equal(manager.getSnapshot().user, null);
  assert.equal(token, null);
  manager.stop();
  manager.stop();
  assert.equal(unsubscribed, 1);
  token = 'another-token';
  unauthorized();
  assert.equal(token, null);
});

test('session manager logout clears authenticated identity and profile updates replace the user', async () => {
  let token = 'account-jwt';
  const originalUser = { id: 'user-1', email: 'lucia@example.com', is_active: true, role: 'user', created_at: 'now', profile: { name: 'Lucía' } };
  const manager = new AuthSessionManager({
    getAccessToken: () => token,
    clearAccessToken() { token = null; },
    onAuthUnauthorized: () => () => {},
    getCurrentUser: async () => originalUser,
  });
  await manager.refreshUser();
  const updatedUser = { ...originalUser, profile: { name: 'Lucía Fernández' } };
  manager.updateUser(updatedUser);
  assert.equal(manager.getSnapshot().user.profile.name, 'Lucía Fernández');

  manager.logout();
  assert.equal(token, null);
  assert.equal(manager.getSnapshot().user, null);
  assert.equal(manager.getSnapshot().isAuthenticated, false);
  manager.stop();
});

test('logout navigates only after session cleanup succeeds', async () => {
  const events = [];
  await logoutAndNavigate(async () => { events.push('cleanup'); }, () => events.push('navigate'));
  assert.deepEqual(events, ['cleanup', 'navigate']);

  events.length = 0;
  await assert.rejects(logoutAndNavigate(async () => {
    events.push('cleanup');
    throw new Error('sensitive storage failure');
  }, () => events.push('navigate')), /sensitive storage failure/);
  assert.deepEqual(events, ['cleanup']);
});

test('logout feedback reports success, hides cleanup errors, and always resets loading', async () => {
  const states = [];
  await logoutWithFeedback(async () => states.push('cleanup'), () => states.push('navigate'),
    (value) => states.push(['loading', value]), (value) => states.push(['error', value]),
    (value) => states.push(['success', value]));
  assert.deepEqual(states, [
    ['loading', true], ['error', ''], ['success', false], 'cleanup', ['success', true], 'navigate', ['loading', false],
  ]);

  states.length = 0;
  await logoutWithFeedback(async () => { throw new Error('secret cleanup details'); },
    () => states.push('navigate'), (value) => states.push(['loading', value]),
    (value) => states.push(['error', value]), (value) => states.push(['success', value]));
  assert.equal(states.at(-1)[0], 'loading');
  assert.equal(states.at(-1)[1], false);
  assert.ok(states.some(([key, value]) => key === 'error' && /try again/.test(value)));
  assert.ok(!states.includes('navigate'));
  assert.ok(!states.some((item) => Array.isArray(item) && String(item[1]).includes('secret cleanup details')));
});

test('provider guard withholds protected content until validation and hook requires provider', () => {
  const manager = new AuthSessionManager({
    getAccessToken: () => 'stored-jwt',
    clearAccessToken() {},
    onAuthUnauthorized: () => () => {},
    getCurrentUser: async () => ({ id: 'user-1', email: 'lucia@example.com', is_active: true, role: 'user', created_at: 'now' }),
  });
  const markup = renderToStaticMarkup(createElement(AuthProvider, { sessionManager: manager },
    createElement(AuthGuard, null, createElement('p', null, 'Secret protected content'))));
  assert.match(markup, /Validating your session/);
  assert.doesNotMatch(markup, /Secret protected content/);
  assert.throws(() => renderToStaticMarkup(createElement(useAuthConsumer)), /inside an AuthProvider/);
});

test('public auth completion refreshes the user before navigating and stays put on failure', async () => {
  const events = [];
  const user = { id: 'user-1', email: 'lucia@example.com', is_active: true, role: 'user', created_at: 'now' };

  assert.equal(await completeAuthentication(async () => {
    events.push('refresh');
    return user;
  }, () => events.push('navigate')), true);
  assert.deepEqual(events, ['refresh', 'navigate']);

  events.length = 0;
  assert.equal(await completeAuthentication(async () => {
    events.push('refresh');
    return null;
  }, () => events.push('navigate')).catch((error) => {
    assert.ok(error instanceof AuthenticationCompletionError);
    assert.equal(error.kind, 'session');
    return false;
  }), false);
  assert.deepEqual(events, ['refresh']);

  await assert.rejects(completeAuthentication(async () => ({ id: 'user-2' }),
    () => events.push('malformed-user-navigation')), (error) => {
    assert.ok(error instanceof AuthenticationCompletionError);
    assert.equal(error.kind, 'session');
    return true;
  });
  assert.ok(!events.includes('malformed-user-navigation'));
});

test('authentication completion categorizes refresh rejection and never redirects', async () => {
  const events = [];
  await assert.rejects(completeAuthentication(async () => {
    events.push('refresh');
    throw new Error('private backend failure');
  }, () => events.push('navigate')), (error) => {
    assert.ok(error instanceof AuthenticationCompletionError);
    assert.equal(error.kind, 'temporary');
    assert.doesNotMatch(error.message, /private backend failure/);
    return true;
  });
  assert.deepEqual(events, ['refresh']);

  await assert.rejects(completeAuthentication(async () => {
    throw new AuthApiError('unauthorized', 401);
  }, () => events.push('unauthorized-navigation')), (error) => {
    assert.ok(error instanceof AuthenticationCompletionError);
    assert.equal(error.kind, 'session');
    return true;
  });
  assert.ok(!events.includes('unauthorized-navigation'));
});

test('authentication completion feedback reports success and cleans loading after failures', async () => {
  const states = [];
  await completeAuthenticationWithFeedback(async () => ({
    id: 'user-1', email: 'lucia@example.com', is_active: true, role: 'user', created_at: 'now',
  }), () => states.push('navigate'), (value) => states.push(['loading', value]),
  (value) => states.push(['message', value]), (value) => states.push(['success', value]));
  assert.deepEqual(states, [
    ['loading', true], ['message', ''], ['success', false], ['success', true], 'navigate', ['loading', false],
  ]);

  states.length = 0;
  await completeAuthenticationWithFeedback(async () => { throw new Error('private failure'); },
    () => states.push('navigate'), (value) => states.push(['loading', value]),
    (value) => states.push(['message', value]), (value) => states.push(['success', value]));
  assert.equal(states.at(-1)[0], 'loading');
  assert.equal(states.at(-1)[1], false);
  assert.ok(states.some(([key, value]) => key === 'message' && /Check your connection/.test(value)));
  assert.ok(!states.includes('navigate'));
});

function useAuthConsumer() {
  useAuth();
  return null;
}

test('failed public login preserves an existing session and does not notify protected handlers', async () => {
  auth.setAccessToken('existing-jwt');
  let notifications = 0;
  const unsubscribe = auth.onAuthUnauthorized(() => { notifications += 1; });
  let captured;
  globalThis.fetch = async (input, init) => {
    captured = { input, init };
    return jsonResponse({ detail: 'Incorrect email or password' }, 401);
  };

  await assert.rejects(
    authApi.authApi.login({ email: 'lucia@example.com', password: 'not-stored-password' }),
    /Incorrect email or password/,
  );
  unsubscribe();

  assert.equal(captured.input, '/api/auth/login');
  assert.equal(captured.init.headers['Content-Type'], 'application/json');
  assert.deepEqual(JSON.parse(captured.init.body), {
    email: 'lucia@example.com',
    password: 'not-stored-password',
  });
  assert.equal(auth.getAccessToken(), 'existing-jwt');
  assert.equal(notifications, 0);
  assert.equal([...storage.values()].includes('not-stored-password'), false);
});

test('successful login saves access_token and sends the FastAPI JSON contract', async () => {
  let captured;
  globalThis.fetch = async (input, init) => {
    captured = { input, init };
    return jsonResponse({ access_token: 'new-jwt', token_type: 'bearer' });
  };

  const response = await authApi.authApi.login({ email: 'lucia@example.com', password: 'safe-in-transit' });

  assert.equal(captured.input, '/api/auth/login');
  assert.equal(captured.init.method, 'POST');
  assert.deepEqual(JSON.parse(captured.init.body), { email: 'lucia@example.com', password: 'safe-in-transit' });
  assert.equal(response.access_token, 'new-jwt');
  assert.equal(auth.getAccessToken(), 'new-jwt');
  assert.equal([...storage.values()].includes('safe-in-transit'), false);
});

test('authentication API rejects malformed, empty, and structurally invalid success responses safely', async () => {
  const invalidResponses = [
    { response: () => textResponse('{"access_token":'), description: /invalid response/i },
    { response: () => textResponse(''), description: /empty|invalid response/i },
    { response: () => jsonResponse({ token_type: 'bearer' }), description: /unexpected data/i },
    { response: () => jsonResponse({ access_token: 'must-not-store' }), description: /unexpected data/i },
    { response: () => jsonResponse({ access_token: 42, token_type: 'bearer' }), description: /unexpected data/i },
    { response: () => jsonResponse({ access_token: 'token', token_type: 'mac' }), description: /unexpected data/i },
  ];
  for (const { response, description } of invalidResponses) {
    auth.clearAccessToken();
    globalThis.fetch = async () => response();
    await assert.rejects(authApi.authApi.login({ email: 'lucia@example.com', password: 'private' }), (error) => {
      assert.ok(error instanceof AuthApiError);
      assert.match(error.message, description);
      assert.doesNotMatch(error.message, /must-not-store|private|SyntaxError|JSON/);
      return true;
    });
    assert.equal(auth.getAccessToken(), null);
  }
});

test('authentication API validates user, profile, and message response shapes', async () => {
  globalThis.fetch = async (input) => input === '/api/users' || input === '/api/auth/me'
    ? jsonResponse(validUser)
    : jsonResponse(validProfile);
  assert.deepEqual(await authApi.authApi.register({ email: 'lucia@example.com', password: 'private' }), validUser);
  assert.deepEqual(await authApi.authApi.getCurrentUser(), validUser);
  assert.deepEqual(await authApi.authApi.updateCurrentProfile({ name: 'Lucía' }), validProfile);

  globalThis.fetch = async () => jsonResponse({ id: 'user-1', email: 'not-an-email', is_active: 'yes' });
  await assert.rejects(authApi.authApi.register({ email: 'lucia@example.com', password: 'private' }), /unexpected data/i);
  globalThis.fetch = async () => jsonResponse({ message: 123 });
  await assert.rejects(authApi.authApi.forgotPassword('lucia@example.com'), /unexpected data/i);
});

test('forgot-password validates email and uses the public API proxy without bearer credentials', async () => {
  assert.equal(validateForgotPasswordEmail(''), 'Enter your email address.');
  assert.equal(validateForgotPasswordEmail('not-an-email'), 'Enter a valid email address.');
  assert.equal(validateForgotPasswordEmail('  lucia@example.com  '), '');

  auth.setAccessToken('must-not-be-sent');
  let captured;
  globalThis.fetch = async (input, init) => {
    captured = { input, init, headers: new Headers(init.headers) };
    return jsonResponse({ message: 'If that address is registered, you will receive a link shortly.' });
  };

  await authApi.authApi.forgotPassword('lucia@example.com');

  assert.equal(captured.input, '/api/auth/forgot-password');
  assert.equal(captured.init.method, 'POST');
  assert.equal(captured.headers.get('Content-Type'), 'application/json');
  assert.equal(captured.headers.has('Authorization'), false);
  assert.deepEqual(JSON.parse(captured.init.body), { email: 'lucia@example.com' });
});

test('forgot-password API formats server errors and network failures', async () => {
  globalThis.fetch = async () => jsonResponse({ detail: 'Service unavailable' }, 503);
  await assert.rejects(authApi.authApi.forgotPassword('lucia@example.com'), /authentication service is temporarily unavailable/i);

  globalThis.fetch = async () => { throw new TypeError('network down'); };
  await assert.rejects(authApi.authApi.forgotPassword('lucia@example.com'), /Could not reach the authentication API/);
});

test('forgot-password form renders accessible email and disabled-ready submit controls', () => {
  const markup = renderToStaticMarkup(createElement(ForgotPasswordForm));
  assert.match(markup, /for="forgot-password-email"/);
  assert.match(markup, /id="forgot-password-email"[^>]*type="email"[^>]*required/);
  assert.match(markup, /Send reset link/);
  assert.doesNotMatch(markup, /If that address is registered/);
});

test('forgot-password route links back to login', async () => {
  const source = await (await import('node:fs/promises')).readFile(new URL('../src/app/forgot-password/page.tsx', import.meta.url), 'utf8');
  assert.match(source, /href="\/login"/);
});

test('reset-password validates non-empty password and matching confirmation', () => {
  assert.equal(validateResetPassword('', ''), 'Enter a new password.');
  assert.equal(validateResetPassword('new-password', ''), 'Confirm your new password.');
  assert.equal(validateResetPassword('new-password', 'different-password'), 'The passwords do not match.');
  assert.equal(validateResetPassword('new-password', 'new-password'), '');
  assert.equal(validateResetPassword('a'.repeat(72), 'a'.repeat(72)), '');
  assert.match(validateResetPassword('a'.repeat(73), 'a'.repeat(73)), /72 UTF-8 bytes/);
  assert.equal(passwordPolicy.passwordByteLength('é'.repeat(36)), 72);
  assert.equal(passwordPolicy.passwordByteLength('é'.repeat(37)), 74);
  assert.match(validateResetPassword('é'.repeat(37), 'é'.repeat(37)), /72 UTF-8 bytes/);
});

test('reset-password API sends token and new_password through plain fetch only', async () => {
  auth.setAccessToken('existing-login-token');
  let captured;
  globalThis.fetch = async (input, init) => {
    captured = { input, init, headers: new Headers(init.headers) };
    return jsonResponse({ message: 'Password reset successfully.' });
  };

  await authApi.authApi.resetPassword('one-time-reset-token', 'new-password');

  assert.equal(captured.input, '/api/auth/reset-password');
  assert.equal(captured.init.method, 'POST');
  assert.equal(captured.headers.get('Content-Type'), 'application/json');
  assert.equal(captured.headers.has('Authorization'), false);
  assert.deepEqual(JSON.parse(captured.init.body), {
    token: 'one-time-reset-token',
    new_password: 'new-password',
  });
  assert.equal(auth.getAccessToken(), 'existing-login-token');
  assert.equal([...storage.values()].includes('one-time-reset-token'), false);
  assert.equal([...storage.values()].includes('new-password'), false);
});

test('reset-password API preserves status for invalid or expired token errors', async () => {
  globalThis.fetch = async () => jsonResponse({ detail: 'Invalid or expired password reset token.' }, 400);
  await assert.rejects(authApi.authApi.resetPassword('bad-token', 'new-password'), (error) => {
    assert.ok(error instanceof AuthApiError);
    assert.equal(error.status, 400);
    assert.match(error.message, /Invalid or expired/);
    return true;
  });
});

test('reset-password route wraps query param consumer in Suspense', async () => {
  const source = await (await import('node:fs/promises')).readFile(new URL('../src/app/reset-password/page.tsx', import.meta.url), 'utf8');
  assert.match(source, /useSearchParams\(\)/);
  assert.match(source, /searchParams\.get\('token'\)/);
  assert.match(source, /useState<string \| null>\(\(\) =>/);
  assert.match(source, /useEffect\(\(\) =>/);
  assert.match(source, /removeResetTokenFromUrl\(\)/);
  assert.match(source, /<ResetPasswordForm token=\{token\} \/>/);
  assert.match(source, /<Suspense/);
  assert.match(source, /value\.trim\(\)/);
});

test('reset-password URL cleanup replaces history without reloading and preserves other URL state', () => {
  const originalLocation = window.location;
  const originalHistory = window.history;
  let replacement;
  window.location.href = 'http://localhost:5173/reset-password?token=temporary-token&keep=1#form';
  const token = new URL(window.location.href).searchParams.get('token');
  window.history = {
    state: { route: 'reset' },
    replaceState(state, title, url) {
      replacement = { state, title, url };
      window.location.href = new URL(url, window.location.href).href;
    },
  };
  try {
    removeResetTokenFromUrl();

    assert.equal(token, 'temporary-token');
    assert.deepEqual(replacement, {
      state: { route: 'reset' },
      title: '',
      url: '/reset-password?keep=1#form',
    });
    assert.equal(new URL(window.location.href).searchParams.has('token'), false);
    assert.equal(new URL(window.location.href).searchParams.get('keep'), '1');
    assert.equal(new URL(window.location.href).hash, '#form');
    assert.equal(token, 'temporary-token');
  } finally {
    window.location = originalLocation;
    window.history = originalHistory;
  }
});

test('reset-password route sends no-referrer policy and refresh without token remains recoverable', async () => {
  const config = await (await import('node:fs/promises')).readFile(new URL('../next.config.ts', import.meta.url), 'utf8');
  const page = await (await import('node:fs/promises')).readFile(new URL('../src/app/reset-password/page.tsx', import.meta.url), 'utf8');
  const form = await (await import('node:fs/promises')).readFile(new URL('../src/components/ResetPasswordForm.tsx', import.meta.url), 'utf8');
  assert.match(config, /source: '\/reset-password'[\s\S]*?key: 'Referrer-Policy', value: 'no-referrer'/);
  assert.match(form, /This reset link is missing its token/);
  assert.match(form, /href="\/forgot-password"/);
  assert.match(form, /disabled=\{!token \|\| loading\}/);
  assert.match(page, /searchParams\.get\('token'\)/);
  assert.doesNotMatch(`${page}\n${form}`, /localStorage|sessionStorage|document\.cookie/);
});

test('reset-password form handles missing/rejected tokens and never redirects token to login', async () => {
  const source = await (await import('node:fs/promises')).readFile(new URL('../src/components/ResetPasswordForm.tsx', import.meta.url), 'utf8');
  assert.match(source, /missing its token/);
  assert.match(source, /invalid, expired, or has already been used/);
  assert.match(source, /href="\/forgot-password"/);
  assert.match(source, /router\.replace\('\/login\?passwordReset=success'\)/);
  assert.doesNotMatch(source, /localStorage|sessionStorage|console\.(log|error)/);
  assert.match(source, /submitting\.current \|\| !token/);
});

test('reset-password form and login success notice expose accessible status markup', async () => {
  const resetSource = await (await import('node:fs/promises')).readFile(new URL('../src/components/ResetPasswordForm.tsx', import.meta.url), 'utf8');
  const successSource = await (await import('node:fs/promises')).readFile(new URL('../src/components/PasswordResetSuccessNotice.tsx', import.meta.url), 'utf8');
  assert.match(resetSource, /id="reset-password-new"[^\n]*type="password"/);
  assert.match(resetSource, /id="reset-password-confirm"[^\n]*type="password"/);
  assert.match(successSource, /role="status"/);
  assert.match(successSource, /Your password has been reset/);
  assert.equal(typeof ResetPasswordForm, 'function');
  assert.equal(typeof PasswordResetSuccessNotice, 'function');
});

test('change-password validates required fields and matching new password confirmation', () => {
  const values = { currentPassword: '', newPassword: '', confirmPassword: '' };
  assert.equal(validateChangePassword(values), 'Enter your current password.');
  assert.equal(validateChangePassword({ ...values, currentPassword: 'current' }), 'Enter a new password.');
  assert.equal(validateChangePassword({ ...values, currentPassword: 'current', newPassword: 'new' }), 'Confirm your new password.');
  assert.equal(validateChangePassword({ currentPassword: 'current', newPassword: 'new', confirmPassword: 'different' }), 'The new passwords do not match.');
  assert.equal(validateChangePassword({ currentPassword: 'current', newPassword: 'new', confirmPassword: 'new' }), '');
  assert.equal(validateChangePassword({ currentPassword: 'a'.repeat(72), newPassword: 'b'.repeat(72), confirmPassword: 'b'.repeat(72) }), '');
  assert.match(validateChangePassword({ currentPassword: 'a'.repeat(73), newPassword: 'b', confirmPassword: 'b' }), /72 UTF-8 bytes/);
  assert.match(validateChangePassword({ currentPassword: 'current', newPassword: 'é'.repeat(37), confirmPassword: 'é'.repeat(37) }), /72 UTF-8 bytes/);
});

test('change-password API uses authenticated fetch and sends expected JSON payload', async () => {
  auth.setAccessToken('account-session-jwt');
  let captured;
  globalThis.fetch = async (input, init) => {
    captured = { input, init, headers: new Headers(init.headers) };
    return jsonResponse({ message: 'Password changed successfully.' });
  };

  await authApi.authApi.changePassword('current-secret', 'new-secret');

  assert.equal(captured.input, '/api/auth/change-password');
  assert.equal(captured.init.method, 'POST');
  assert.equal(captured.headers.get('Authorization'), 'Bearer account-session-jwt');
  assert.equal(captured.headers.get('Content-Type'), 'application/json');
  assert.equal(captured.init.cache, 'no-store');
  assert.deepEqual(JSON.parse(captured.init.body), {
    current_password: 'current-secret',
    new_password: 'new-secret',
  });
  assert.equal([...storage.values()].includes('current-secret'), false);
  assert.equal([...storage.values()].includes('new-secret'), false);
});

test('change-password API preserves unauthorized session handling', async () => {
  auth.setAccessToken('expired-account-jwt');
  let notifications = 0;
  const unsubscribe = auth.onAuthUnauthorized(() => { notifications += 1; });
  globalThis.fetch = async () => jsonResponse({ detail: 'Could not validate credentials' }, 401);

  await assert.rejects(authApi.authApi.changePassword('current', 'new'), (error) => {
    assert.ok(error instanceof AuthApiError);
    assert.equal(error.status, 401);
    return true;
  });
  unsubscribe();

  assert.equal(auth.getAccessToken(), null);
  assert.equal(notifications, 1);
});

test('change-password API identifies incorrect current-password response', async () => {
  globalThis.fetch = async () => jsonResponse({ detail: 'Current password is incorrect.' }, 400);
  await assert.rejects(authApi.authApi.changePassword('wrong', 'new'), /Current password is incorrect/);
});

test('change-password page is protected and account profile exposes navigation', async () => {
  const page = await (await import('node:fs/promises')).readFile(new URL('../src/app/account/change-password/page.tsx', import.meta.url), 'utf8');
  const profilePage = await (await import('node:fs/promises')).readFile(new URL('../src/app/account/profile/page.tsx', import.meta.url), 'utf8');
  assert.match(page, /<ProtectedPage>/);
  assert.match(profilePage, /href="\/account\/change-password">Change password/);
});

test('change-password form exposes password fields, accessible status, and no browser persistence', async () => {
  const source = await (await import('node:fs/promises')).readFile(new URL('../src/components/ChangePasswordForm.tsx', import.meta.url), 'utf8');
  assert.match(source, /id="change-password-current"[^\n]*type="password"/);
  assert.match(source, /id="change-password-new"[^\n]*type="password"/);
  assert.match(source, /id="change-password-confirm"[^\n]*type="password"/);
  assert.match(source, /Your current password is incorrect/);
  assert.match(source, /Your password has been changed successfully/);
  assert.match(source, /setCurrentPassword\(''\)/);
  assert.match(source, /setNewPassword\(''\)/);
  assert.match(source, /setConfirmPassword\(''\)/);
  assert.doesNotMatch(source, /localStorage|sessionStorage|console\.(log|error)/);
  assert.equal(typeof ChangePasswordForm, 'function');
});

test('registration posts the supported user registration payload', async () => {
  let captured;
  const user = { id: 'user-1', email: 'lucia@example.com', is_active: true, role: 'user', created_at: '2026-12-11T00:00:00Z' };
  globalThis.fetch = async (input, init) => {
    captured = { input, init };
    return jsonResponse(user, 201);
  };
  const payload = { email: 'lucia@example.com', password: 'pw', name: 'Lucía', phone: '555', address: 'Medellín' };

  assert.deepEqual(await authApi.authApi.register(payload), user);
  assert.equal(captured.input, '/api/users');
  assert.equal(captured.init.method, 'POST');
  assert.equal(captured.init.headers['Content-Type'], 'application/json');
  assert.deepEqual(JSON.parse(captured.init.body), payload);
  assert.equal([...storage.values()].includes('pw'), false);
});

test('register-and-login authenticates after creating the account', async () => {
  const calls = [];
  const api = {
    async register(payload) { calls.push(['register', payload]); },
    async login(credentials) { calls.push(['login', credentials]); },
  };
  const registration = { email: 'new@example.com', password: 'private', name: 'New User' };
  const credentials = { email: 'new@example.com', password: 'private' };

  await authFormActions.registerAndLogin(registration, credentials, api);

  assert.deepEqual(calls, [['register', registration], ['login', credentials]]);
});

test('login failure after registration is marked and never retries account creation', async () => {
  let registrations = 0;
  let loginAttempts = 0;
  const api = {
    async register() { registrations += 1; },
    async login() { loginAttempts += 1; throw new Error('temporary login failure'); },
  };
  const registration = { email: 'new@example.com', password: 'private' };
  const credentials = { email: 'new@example.com', password: 'private' };

  await assert.rejects(
    authFormActions.registerAndLogin(registration, credentials, api),
    authFormActions.RegistrationSignInError,
  );
  // The form's recovery path calls login only once the account-created state is set.
  await assert.rejects(api.login(credentials), /temporary login failure/);

  assert.equal(registrations, 1);
  assert.equal(loginAttempts, 2);
});

test('registration success followed by session verification failure preserves account recovery without re-registering', async () => {
  let registrations = 0;
  let loginAttempts = 0;
  const api = {
    async register() { registrations += 1; },
    async login() { loginAttempts += 1; },
  };
  await authFormActions.registerAndLogin(
    { email: 'new@example.com', password: 'private' },
    { email: 'new@example.com', password: 'private' },
    api,
  );

  const feedback = [];
  await completeAuthenticationWithFeedback(async () => null, () => feedback.push('navigate'),
    (value) => feedback.push(['loading', value]), (value) => feedback.push(['message', value]),
    (value) => feedback.push(['success', value]));
  assert.equal(registrations, 1);
  assert.equal(loginAttempts, 1);
  assert.ok(feedback.some(([key, value]) => key === 'message' && /sign in again/i.test(value)));
  assert.ok(!feedback.includes('navigate'));
});

test('authentication forms render labeled, required, appropriately typed controls', () => {
  const login = renderToStaticMarkup(createElement(LoginForm, { onAuthenticated() {} }));
  const register = renderToStaticMarkup(createElement(RegisterForm, { onAuthenticated() {} }));

  assert.match(login, /for="login-email"/);
  assert.match(login, /id="login-email"[^>]*type="email"[^>]*required/);
  assert.match(login, /id="login-password"[^>]*type="password"[^>]*required/);
  assert.match(register, /for="register-email"/);
  assert.match(register, /id="register-phone"[^>]*type="tel"/);
  assert.match(register, /id="register-address"[^>]*type="text"/);
  assert.match(register, /id="register-email"[^>]*required/);
  assert.match(register, /id="register-password"[^>]*required/);
});

test('login form shows an accessible forgot-password link to the recovery route', () => {
  const login = renderToStaticMarkup(createElement(LoginForm, { onAuthenticated() {} }));
  assert.match(login, /<a href="\/forgot-password">Forgot your password\?<\/a>/);
  assert.ok(login.indexOf('id="login-password"') < login.indexOf('Forgot your password?'));
});

test('login errors preserve invalid credentials and replace unexpected backend details', () => {
  assert.equal(loginErrorMessage(new Error('Incorrect email or password')), 'The email or password is incorrect.');
  const safeMessage = loginErrorMessage(new Error('Traceback at /srv/app/auth.py token=secret-value'));
  assert.match(safeMessage, /Check your connection and try again/);
  assert.match(safeMessage, /recovery link/);
  assert.doesNotMatch(safeMessage, /Traceback|\/srv\/app|secret-value|HTTP/);
});

test('registration errors preserve duplicate and known-field guidance without echoing server messages', () => {
  assert.equal(registrationErrorMessage(new Error('HTTP 409: internal duplicate detail')), 'An account with this email already exists.');
  assert.deepEqual(registrationFieldErrors('body → email: rejected at /internal/validator.py secret=xyz'), {
    email: 'Check the email field and try again.',
  });
  assert.equal(registrationFieldErrors('unknown_field: private stack detail').unknown_field, undefined);
  const safeMessage = registrationErrorMessage(new Error('Traceback /srv/app/users.py HTTP 503 secret=xyz'));
  assert.match(safeMessage, /Check your connection and try again/);
  assert.doesNotMatch(safeMessage, /Traceback|\/srv\/app|HTTP|secret=xyz/);
});

test('supplier dashboard uses authenticated identity and exposes account and logout actions', async () => {
  const source = await (await import('node:fs/promises')).readFile(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(source, /user\?\.profile\?\.name\?\.trim\(\) \|\| user\?\.email/);
  assert.match(source, /href="\/account\/profile"/);
  assert.match(source, /logoutWithFeedback\(/);
  assert.match(source, /router\.replace\('\/login\?loggedOut=success'\)/);
  assert.match(source, /disabled=\{logoutLoading\}/);
});

test('account profile shows an accessible loading state before fetching the user', () => {
  const markup = renderToStaticMarkup(createElement(AccountProfile, { onSaved() {} }));

  assert.match(markup, /Loading your profile/);
  assert.match(markup, /aria-busy="true"/);
});

test('account profile validates name and builds a trimmed nullable update payload', () => {
  assert.deepEqual(accountProfileActions.validateProfile({ name: '   ', phone: '', address: '' }), {
    name: 'Name cannot contain only spaces.',
  });
  assert.deepEqual(accountProfileActions.validateProfile({ name: '', phone: '', address: '' }), {});
  assert.deepEqual(accountProfileActions.toProfilePayload({ name: '  Lucia  ', phone: ' 555 ', address: ' ' }), {
    name: 'Lucia', phone: '555', address: null,
  });
});

test('account profile maps backend validation details to editable fields', () => {
  assert.deepEqual(accountProfileActions.profileFieldErrors('name: String should have at least 1 character. phone: Invalid phone'), {
    name: 'String should have at least 1 character',
    phone: 'Invalid phone',
  });
});

test('current-user and profile-update requests use protected FastAPI routes', async () => {
  auth.setAccessToken('session-jwt');
  const calls = [];
  const currentUser = { id: 'user-1', email: 'lucia@example.com', is_active: true, role: 'user', created_at: '2026-12-11T00:00:00Z', profile: null };
  const profile = { id: 'profile-1', user_id: 'user-1', name: 'Lucía', phone: null, address: 'Medellín' };
  globalThis.fetch = async (input, init) => {
    calls.push({ input, init, headers: new Headers(init.headers) });
    return jsonResponse(input === '/api/auth/me' ? currentUser : profile);
  };

  assert.deepEqual(await authApi.authApi.getCurrentUser(), currentUser);
  assert.deepEqual(await authApi.authApi.updateCurrentProfile({ name: 'Lucía', address: 'Medellín' }), profile);

  assert.equal(calls[0].input, '/api/auth/me');
  assert.equal(calls[0].headers.get('Authorization'), 'Bearer session-jwt');
  assert.equal(calls[1].input, '/api/profiles/me');
  assert.equal(calls[1].init.method, 'PUT');
  assert.equal(calls[1].headers.get('Authorization'), 'Bearer session-jwt');
  assert.equal(calls[1].headers.get('Content-Type'), 'application/json');
  assert.deepEqual(JSON.parse(calls[1].init.body), { name: 'Lucía', address: 'Medellín' });
});

test('supplier API keeps list filters and CRUD action request formats', async () => {
  auth.setAccessToken('supplier-jwt');
  const calls = [];
  globalThis.fetch = async (input, init) => {
    calls.push({ input, init, headers: new Headers(init.headers) });
    return input === '/api/suppliers?country=Colombia&category=carne' ? jsonResponse([validSupplier]) : jsonResponse(validSupplier);
  };
  const supplier = { name: 'Test Foods', country: 'Colombia', categories: ['carne'], rate_per_unit: 1, currency: 'COP', status: 'active' };

  await supplierApi.supplierApi.list({ country: 'Colombia', category: 'carne' });
  await supplierApi.supplierApi.create(supplier);
  await supplierApi.supplierApi.updateRate(7, 5.25);
  await supplierApi.supplierApi.updateStatus(7, 'suspended');

  assert.equal(calls[0].input, '/api/suppliers?country=Colombia&category=carne');
  assert.equal(calls[0].headers.get('Authorization'), 'Bearer supplier-jwt');
  assert.equal(calls[1].input, '/api/suppliers');
  assert.equal(calls[1].init.method, 'POST');
  assert.deepEqual(JSON.parse(calls[1].init.body), supplier);
  assert.equal(calls[2].input, '/api/suppliers/7/rate');
  assert.equal(calls[2].init.method, 'PATCH');
  assert.deepEqual(JSON.parse(calls[2].init.body), { rate_per_unit: 5.25 });
  assert.equal(calls[3].input, '/api/suppliers/7/status');
  assert.equal(calls[3].init.method, 'PATCH');
  assert.deepEqual(JSON.parse(calls[3].init.body), { status: 'suspended' });
  assert.ok(calls.every((call) => call.headers.get('Authorization') === 'Bearer supplier-jwt'));
});

test('supplier API validates successful supplier and supplier-list response structures', async () => {
  globalThis.fetch = async (input, init) => input === '/api/suppliers' && !init?.method
    ? jsonResponse([validSupplier])
    : jsonResponse(validSupplier, 201);
  assert.deepEqual(await supplierApi.supplierApi.list(), [validSupplier]);
  const payload = { name: 'Test Foods', country: 'Colombia', categories: ['carne'], rate_per_unit: 1, currency: 'COP', status: 'active' };
  assert.deepEqual(await supplierApi.supplierApi.create(payload), validSupplier);

  globalThis.fetch = async () => jsonResponse([validSupplier]);
  assert.deepEqual(await supplierApi.supplierApi.list(), [validSupplier]);

  const invalidResponses = [
    () => textResponse('{broken'),
    () => textResponse(''),
    () => jsonResponse({ id: 7 }),
    () => jsonResponse({ ...validSupplier, id: '7' }),
    () => jsonResponse({ ...validSupplier, categories: ['unknown-category'] }),
    () => jsonResponse({ ...validSupplier, rate_per_unit: '1' }),
    () => jsonResponse({ ...validSupplier, updated_at: 'not-a-date' }),
    () => jsonResponse({ ...validSupplier, contact_email: 7 }),
  ];
  for (const response of invalidResponses) {
    globalThis.fetch = async () => response();
    await assert.rejects(supplierApi.supplierApi.updateRate(7, 2), (error) => {
      assert.ok(error instanceof supplierApi.SupplierApiError);
      assert.match(error.message, /empty|invalid response|unexpected data/i);
      assert.doesNotMatch(error.message, /SyntaxError|JSON|not-a-date/);
      return true;
    });
  }

  globalThis.fetch = async () => jsonResponse({ id: '7' });
  await assert.rejects(supplierApi.supplierApi.list(), /unexpected data/i);
});

test('supplier API maps backend errors to safe messages and preserves network handling', async () => {
  globalThis.fetch = async () => jsonResponse({
    detail: [{ loc: ['body', 'rate_per_unit'], msg: 'Traceback /srv/app/secret.py token=private' }],
  }, 422);
  await assert.rejects(supplierApi.supplierApi.updateRate(7, -1), (error) => {
    assert.match(error.message, /Check the rate per unit and try again/);
    assert.doesNotMatch(error.message, /Traceback|\/srv\/app|token=private|HTTP 422/);
    return true;
  });

  assert.equal(supplierApi.readApiError({ detail: 'raw internal detail' }, 503), 'The supplier service is temporarily unavailable. Please try again later.');
  assert.doesNotMatch(supplierApi.readApiError({ detail: 'raw internal detail' }, 503), /raw internal detail|HTTP/);
  assert.match(supplierApi.supplierWriteErrorMessage(new Error('unexpected raw detail'), 'register'), /Check the directory before trying again to avoid creating a duplicate/);
  assert.match(supplierApi.supplierWriteErrorMessage(new Error('unexpected raw detail'), 'update'), /Refresh the directory to confirm the current value/);
  assert.doesNotMatch(supplierApi.supplierWriteErrorMessage(new Error('unexpected raw detail'), 'update'), /unexpected raw detail/);

  globalThis.fetch = async () => { throw new TypeError('network down'); };
  await assert.rejects(supplierApi.supplierApi.list(), /Could not reach the supplier API/);
});

test('storage helpers and protected fetch are safe when window is unavailable', async () => {
  delete globalThis.window;
  assert.doesNotThrow(() => auth.setAccessToken('server-token'));
  assert.equal(auth.getAccessToken(), null);
  assert.doesNotThrow(() => auth.clearAccessToken());
  globalThis.fetch = async (_input, init) => {
    assert.equal(new Headers(init.headers).has('Authorization'), false);
    return jsonResponse({ ok: true });
  };
  await assert.doesNotReject(auth.authenticatedFetch('/api/private'));
});
