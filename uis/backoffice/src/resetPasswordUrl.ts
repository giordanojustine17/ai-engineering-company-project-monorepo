/** Remove a reset credential from the address bar without navigating. */
export function removeResetTokenFromUrl(): void {
  if (typeof window === 'undefined') return;

  const currentUrl = new URL(window.location.href);
  if (!currentUrl.searchParams.has('token')) return;

  currentUrl.searchParams.delete('token');
  const safeUrl = `${currentUrl.pathname}${currentUrl.search}${currentUrl.hash}`;
  window.history.replaceState(window.history.state, '', safeUrl);
}
