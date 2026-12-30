import { removeResetTokenFromUrl } from '../src/resetPasswordUrl';

describe('removeResetTokenFromUrl', () => {
  test('removes only the reset token while preserving other URL state without navigation', () => {
    // Arrange
    window.history.replaceState({ preserved: true }, '', '/reset-password?token=secret&next=%2Faccount#form');
    const replaceState = jest.spyOn(window.history, 'replaceState');

    // Act
    removeResetTokenFromUrl();

    // Assert
    expect(window.location.pathname + window.location.search + window.location.hash).toBe('/reset-password?next=%2Faccount#form');
    expect(replaceState).toHaveBeenCalledWith({ preserved: true }, '', '/reset-password?next=%2Faccount#form');
    replaceState.mockRestore();
  });

  test('does not rewrite the URL when no token is present', () => {
    // Arrange
    window.history.replaceState(null, '', '/reset-password?next=%2Flogin');
    const replaceState = jest.spyOn(window.history, 'replaceState');

    // Act
    removeResetTokenFromUrl();

    // Assert
    expect(replaceState).not.toHaveBeenCalled();
    replaceState.mockRestore();
  });
});