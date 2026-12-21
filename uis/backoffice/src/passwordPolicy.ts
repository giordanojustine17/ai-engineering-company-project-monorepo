export const MAX_PASSWORD_BYTES = 72;
export const PASSWORD_TOO_LONG_MESSAGE = 'Passwords must be 72 UTF-8 bytes or fewer.';

/** Count the bytes bcrypt accepts; JavaScript string length counts UTF-16 units. */
export function passwordByteLength(password: string): number {
  return new TextEncoder().encode(password).length;
}

export function validatePasswordLength(password: string): string {
  return passwordByteLength(password) > MAX_PASSWORD_BYTES
    ? PASSWORD_TOO_LONG_MESSAGE
    : '';
}