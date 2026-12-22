import { MAX_PASSWORD_BYTES, PASSWORD_TOO_LONG_MESSAGE, passwordByteLength, validatePasswordLength } from '../src/passwordPolicy';

describe('passwordPolicy', () => {
  test('counts UTF-8 bytes rather than UTF-16 code units', () => {
    // Arrange
    const password = '🙂'.repeat(18);

    // Act / Assert
    expect(passwordByteLength(password)).toBe(72);
    expect(validatePasswordLength(password)).toBe('');
  });

  test('rejects passwords one UTF-8 byte over the bcrypt limit', () => {
    // Arrange
    const password = `${'a'.repeat(MAX_PASSWORD_BYTES - 1)}é`;

    // Act / Assert
    expect(passwordByteLength(password)).toBe(73);
    expect(validatePasswordLength(password)).toBe(PASSWORD_TOO_LONG_MESSAGE);
  });

  test('accepts an empty string as a length-valid value for caller-specific validation', () => {
    // Act / Assert
    expect(validatePasswordLength('')).toBe('');
  });
});