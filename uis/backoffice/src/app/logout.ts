/** Clear the local session before navigating away from protected content. */
export async function logoutAndNavigate(
  logout: () => void | Promise<void>,
  navigateToLogin: () => void,
): Promise<void> {
  await logout();
  navigateToLogin();
}

/** Handle logout outcomes without leaking the underlying cleanup exception. */
export async function logoutWithFeedback(
  logout: () => void | Promise<void>,
  navigateToLogin: () => void,
  setLoading: (loading: boolean) => void,
  setError: (message: string) => void,
  setSuccess: (success: boolean) => void,
): Promise<void> {
  setLoading(true);
  setError('');
  setSuccess(false);
  try {
    await logoutAndNavigate(logout, () => {
      setSuccess(true);
      navigateToLogin();
    });
  } catch {
    setError('We couldn’t complete sign out. Please try again.');
  } finally {
    setLoading(false);
  }
}