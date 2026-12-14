import { authApi, type LoginPayload } from './authApi';
import type { UserRegistrationPayload } from './authTypes';

export class RegistrationSignInError extends Error {
  constructor() {
    super('The account was created, but sign-in failed.');
    this.name = 'RegistrationSignInError';
  }
}

/** Creates the account once, then signs in; a login error never retries registration. */
export async function registerAndLogin(
  registration: UserRegistrationPayload,
  login: LoginPayload,
  api: Pick<typeof authApi, 'register' | 'login'> = authApi,
): Promise<void> {
  await api.register(registration);
  try {
    await api.login(login);
  } catch {
    throw new RegistrationSignInError();
  }
}