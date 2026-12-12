import type { User } from '../authTypes';

/** Redirect only after the saved token has been validated and a user is available. */
export async function completeAuthentication(
  refreshUser: () => Promise<User | null>,
  navigateToDashboard: () => void,
): Promise<boolean> {
  const user = await refreshUser();
  if (!user) return false;
  navigateToDashboard();
  return true;
}
