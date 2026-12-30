import { AuthApiError } from '../src/authApi';
import { AuthenticationCompletionError, completeAuthentication, completeAuthenticationWithFeedback } from '../src/app/completeAuthentication';
import { logoutAndNavigate, logoutWithFeedback } from '../src/app/logout';
import { passwordByteLength } from '../src/passwordPolicy';
import { validateForgotPasswordEmail } from '../src/components/ForgotPasswordForm';
import { validateResetPassword } from '../src/components/ResetPasswordForm';
import { validateChangePassword } from '../src/components/ChangePasswordForm';
import { loginErrorMessage } from '../src/components/LoginForm';
import { registrationErrorMessage, registrationFieldErrors } from '../src/components/RegisterForm';
import type { User } from '../src/authTypes';

const user: User = {
  id: 'user-1', email: 'buyer@example.com', is_active: true, role: 'user', created_at: '2026-01-02T03:04:05Z',
};

describe('authentication completion', () => {
  test('navigates only after a verified user is refreshed', async () => {
    // Arrange
    const refreshUser = jest.fn().mockResolvedValue(user);
    const navigate = jest.fn();

    // Act
    await expect(completeAuthentication(refreshUser, navigate)).resolves.toBe(true);

    // Assert
    expect(refreshUser).toHaveBeenCalledTimes(1);
    expect(navigate).toHaveBeenCalledTimes(1);
  });

  test.each([
    [null, new AuthApiError('Could not validate credentials', 401), 'session'],
    [null, new Error('offline'), 'temporary'],
    [{ ...user, role: 'root' }, null, 'session'],
  ])('withholds navigation for invalid or unavailable session data', async (returnedUser, failure, kind) => {
    // Arrange
    const refreshUser = failure
      ? jest.fn().mockRejectedValue(failure)
      : jest.fn().mockResolvedValue(returnedUser);
    const navigate = jest.fn();

    // Act / Assert
    await expect(completeAuthentication(refreshUser, navigate)).rejects.toMatchObject({
      name: 'AuthenticationCompletionError',
      kind,
    });
    expect(navigate).not.toHaveBeenCalled();
  });

  test('updates success feedback and always resets loading after completion failure', async () => {
    // Arrange
    const setLoading = jest.fn();
    const setMessage = jest.fn();
    const setSuccess = jest.fn();
    const navigate = jest.fn();

    // Act
    await completeAuthenticationWithFeedback(
      jest.fn().mockRejectedValue(new Error('offline')),
      navigate,
      setLoading,
      setMessage,
      setSuccess,
    );

    // Assert
    expect(setLoading.mock.calls).toEqual([[true], [false]]);
    expect(setMessage).toHaveBeenCalledWith('');
    expect(setMessage).toHaveBeenLastCalledWith(expect.stringContaining('connection'));
    expect(setSuccess).toHaveBeenCalledWith(false);
    expect(navigate).not.toHaveBeenCalled();
  });

  test('sets success before navigating after verified completion', async () => {
    // Arrange
    const events: string[] = [];

    // Act
    await completeAuthenticationWithFeedback(
      async () => user,
      () => events.push('navigate'),
      () => undefined,
      () => undefined,
      (success) => { if (success) events.push('success'); },
    );

    // Assert
    expect(events).toEqual(['success', 'navigate']);
  });
});

describe('logout helpers', () => {
  test('cleans the session before navigating to login', async () => {
    // Arrange
    const events: string[] = [];

    // Act
    await logoutAndNavigate(() => { events.push('logout'); }, () => { events.push('navigate'); });

    // Assert
    expect(events).toEqual(['logout', 'navigate']);
  });

  test('does not navigate when cleanup fails and hides the underlying error', async () => {
    // Arrange
    const logout = jest.fn().mockRejectedValue(new Error('secret cleanup detail'));
    const navigate = jest.fn();
    const setLoading = jest.fn();
    const setError = jest.fn();
    const setSuccess = jest.fn();

    // Act
    await logoutWithFeedback(logout, navigate, setLoading, setError, setSuccess);

    // Assert
    expect(navigate).not.toHaveBeenCalled();
    expect(setError).toHaveBeenLastCalledWith('We couldn’t complete sign out. Please try again.');
    expect(setError.mock.calls.flat().join(' ')).not.toContain('secret cleanup detail');
    expect(setSuccess).toHaveBeenCalledWith(false);
    expect(setLoading).toHaveBeenLastCalledWith(false);
  });

  test('reports success and resets loading after successful cleanup', async () => {
    // Arrange
    const navigate = jest.fn();
    const setLoading = jest.fn();
    const setError = jest.fn();
    const setSuccess = jest.fn();

    // Act
    await logoutWithFeedback(jest.fn(), navigate, setLoading, setError, setSuccess);

    // Assert
    expect(navigate).toHaveBeenCalledTimes(1);
    expect(setSuccess).toHaveBeenLastCalledWith(true);
    expect(setError).toHaveBeenCalledWith('');
    expect(setLoading).toHaveBeenLastCalledWith(false);
  });
});

describe('authentication form validation and safe error mapping', () => {
  test('validates forgot-password email and rejects blank or malformed values', () => {
    expect(validateForgotPasswordEmail(' buyer@example.com ')).toBe('');
    expect(validateForgotPasswordEmail('  ')).toMatch(/enter your email/i);
    expect(validateForgotPasswordEmail('not-an-email')).toMatch(/valid email/i);
  });

  test('validates reset-password match and enforces UTF-8 byte boundary', () => {
    expect(validateResetPassword('safe-secret', 'safe-secret')).toBe('');
    expect(validateResetPassword('secret', '')).toMatch(/confirm/i);
    expect(validateResetPassword('first', 'second')).toMatch(/do not match/i);
    expect(validateResetPassword('🙂'.repeat(19), '🙂'.repeat(19))).toMatch(/72 UTF-8 bytes/i);
    expect(passwordByteLength('🙂'.repeat(18))).toBe(72);
  });

  test('validates change-password fields, match, and password length', () => {
    const valid = { currentPassword: 'old-secret', newPassword: 'new-secret', confirmPassword: 'new-secret' };
    expect(validateChangePassword(valid)).toBe('');
    expect(validateChangePassword({ ...valid, currentPassword: '' })).toMatch(/current password/i);
    expect(validateChangePassword({ ...valid, confirmPassword: 'different' })).toMatch(/do not match/i);
    expect(validateChangePassword({ ...valid, newPassword: '🙂'.repeat(19), confirmPassword: '🙂'.repeat(19) })).toMatch(/72 UTF-8 bytes/i);
  });

  test('maps known login and registration errors while suppressing unexpected details', () => {
    expect(loginErrorMessage(new Error('Incorrect email or password'))).toBe('The email or password is incorrect.');
    expect(loginErrorMessage(new Error('database password=secret'))).toMatch(/unable to sign in/i);
    expect(registrationErrorMessage(new Error('HTTP 409 duplicate email'))).toBe('An account with this email already exists.');
    expect(registrationErrorMessage(new Error('SQL password hidden'))).toMatch(/unable to create your account/i);
  });

  test('maps only recognized registration fields to safe field errors', () => {
    expect(registrationFieldErrors('body → email: invalid. address: missing. password: weak')).toEqual({
      email: 'Check the email field and try again.',
      address: 'Check the address field and try again.',
      password: 'Check the password field and try again.',
    });
    expect(registrationFieldErrors('internal_secret: do not echo')).toEqual({});
  });
});